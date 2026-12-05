"""Serviço de relatórios estratégicos (Fase 7).

Monta o conteúdo do relatório a partir de dados reais:
- séries históricas do Data Hub (via ``get_indicator_history``);
- valores mais recentes (via ``get_municipality_indicators``, com fallback para
  o último ponto da série);
- insights, oportunidades e scores do banco próprio;
- geometria do Hub (contexto territorial, Fase 5).

Nada é inventado: seção sem dados sai com ``status: "unavailable"``, valor
``null`` e as fontes necessárias. O resumo executivo é montado a partir dos
números — quando não há dados, ele diz isso explicitamente.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from ...clients.data_hub.client import DataHubClient
from ...domain.entities import validate_ibge_code
from ...domain.indicators import (
    ECONOMIC_INDICATORS,
    TOURISM_INDICATORS,
    get_indicator_meta,
    get_unavailable_meta,
)
from ...infrastructure.database.models import Insight, OpportunityRecord, Report
from ...infrastructure.database.session import get_session_factory
from ..forecasting.models import clean_points
from ..territorial.regions import VALE_DO_RIBEIRA_MUNICIPALITIES, region_codes
from .templates import METHODOLOGY_REPORTS, REPORT_TEMPLATES

DEFAULT_REGION = "vale-do-ribeira"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt(value: float | None, unit: str | None = None) -> str:
    if value is None:
        return "não disponível"
    if unit == "BRL":
        return f"R$ {value:,.0f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(value, float) and value != int(value):
        return f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{value:,.0f}".replace(",", ".")


async def _history(client: DataHubClient, ibge: str, indicator: str) -> list[dict]:
    raw = await client.get_indicator_history(indicator, territory=ibge)
    points = clean_points(raw if isinstance(raw, list) else [])
    return [{"period": p.period, "value": p.value, "kind": "observed"} for p in points]


async def _latest(
    client: DataHubClient, ibge: str, indicator: str, fallback_to_history: bool = True
) -> dict | None:
    """Valor mais recente do indicador: endpoint de indicadores, com fallback
    para o último ponto da série histórica (desligado no comparativo regional,
    onde só o endpoint de indicadores é fonte de valor atual)."""
    try:
        items = await client.get_municipality_indicators(ibge, indicator=indicator)
    except Exception:
        items = []
    for item in items or []:
        if isinstance(item, dict) and item.get("indicator") == indicator and item.get("value") is not None:
            return {
                "indicator": indicator,
                "value": item.get("value"),
                "unit": item.get("unit"),
                "reference_period": item.get("reference_period") or item.get("period"),
                "source": item.get("source") or "ribeira-data-hub",
                "status": "available",
            }
    series = await _history(client, ibge, indicator)
    if fallback_to_history and series:
        last = series[-1]
        meta = get_indicator_meta(indicator) or {}
        return {
            "indicator": indicator,
            "value": last["value"],
            "unit": meta.get("unit"),
            "reference_period": last["period"],
            "source": meta.get("source") or "ribeira-data-hub",
            "status": "available",
        }
    return None


def _unavailable_row(indicator: str, reason: str) -> dict:
    meta = get_indicator_meta(indicator) or get_unavailable_meta(indicator) or {}
    return {
        "indicator": indicator,
        "value": None,
        "unit": meta.get("unit") if isinstance(meta, dict) else None,
        "reference_period": None,
        "source": meta.get("source") if isinstance(meta, dict) else "ribeira-data-hub",
        "status": "unavailable",
        "reason": reason,
    }


def _section(
    section_id: str,
    title: str,
    indicators: list[dict],
    series: dict[str, list[dict]] | None = None,
    summary: str | None = None,
    limitations: list[str] | None = None,
) -> dict:
    available = sum(1 for row in indicators if row.get("status") == "available")
    if not indicators:
        status = "unavailable"
    elif available == len(indicators):
        status = "available"
    elif available == 0:
        status = "unavailable"
    else:
        status = "partial"
    return {
        "id": section_id,
        "title": title,
        "status": status,
        "summary": summary,
        "indicators": indicators,
        "series": series or {},
        "limitations": limitations or [],
    }


async def _demografia_section(client: DataHubClient, ibge: str) -> dict:
    rows = []
    series: dict[str, list[dict]] = {}
    for code in ["population_estimate", "population_density", "census_territorial_area"]:
        row = await _latest(client, ibge, code)
        rows.append(row if row else _unavailable_row(code, "Sem observação no Data Hub para este município."))
        series[code] = await _history(client, ibge, code)
    pop = next((r for r in rows if r["indicator"] == "population_estimate"), None)
    summary = (
        f"População estimada de {_fmt(pop['value'], 'persons')} habitantes em {pop['reference_period']}."
        if pop and pop.get("status") == "available"
        else "População estimada não disponível para este município."
    )
    return _section("demografia", "Demografia", rows, series, summary)


async def _economia_section(client: DataHubClient, ibge: str) -> dict:
    rows = []
    series: dict[str, list[dict]] = {}
    for code in ECONOMIC_INDICATORS:
        row = await _latest(client, ibge, code)
        rows.append(row if row else _unavailable_row(code, "Sem observação no Data Hub para este município."))
        series[code] = await _history(client, ibge, code)
    gdp = next((r for r in rows if r["indicator"] == "municipality_gdp"), None)
    gdp_pc = next((r for r in rows if r["indicator"] == "municipality_gdp_per_capita"), None)
    parts = []
    if gdp and gdp.get("status") == "available":
        parts.append(f"PIB de {_fmt(gdp['value'], 'BRL')} em {gdp['reference_period']}")
    if gdp_pc and gdp_pc.get("status") == "available":
        parts.append(f"PIB per capita de {_fmt(gdp_pc['value'], 'BRL')} em {gdp_pc['reference_period']}")
    summary = "; ".join(parts) + "." if parts else "Indicadores econômicos não disponíveis para este município."
    return _section(
        "economia",
        "Economia",
        rows,
        series,
        summary,
        ["Valores monetários nominais — sem deflação (sem índice de preços no catálogo)."],
    )


async def _turismo_section(client: DataHubClient, ibge: str) -> dict:
    rows = []
    series: dict[str, list[dict]] = {}
    for code in TOURISM_INDICATORS:
        row = await _latest(client, ibge, code)
        rows.append(row if row else _unavailable_row(code, "Sem observação Cadastur no Data Hub."))
        series[code] = await _history(client, ibge, code)
    total = next((r for r in rows if r["indicator"] == "registered_tourism_providers"), None)
    summary = (
        f"{total['value']:.0f} prestadores turísticos cadastrados (Cadastur) em {total['reference_period']}."
        if total and total.get("status") == "available"
        else "Oferta turística cadastrada não disponível para este município."
    )
    return _section(
        "turismo",
        "Turismo (oferta Cadastur)",
        rows,
        series,
        summary,
        [
            "Demanda, perfil do visitante, ocupação e gastos não têm fonte no catálogo — "
            "não são inferidos da oferta."
        ],
    )


def _lacuna_section(section_id: str, title: str, indicators: list[str], reason: str, required_sources: list[str]) -> dict:
    rows = [_unavailable_row(code, reason) for code in indicators]
    return _section(
        section_id,
        title,
        rows,
        {},
        f"Sem dados: {reason}",
        [f"Fontes necessárias: {', '.join(required_sources)}."],
    )


async def _insights_from_db(session, ibge: str | None) -> tuple[list[dict], list[dict]]:
    query = select(Insight).where(Insight.status == "active")
    if ibge:
        query = query.where(Insight.ibge_code == ibge)
    insights = (await session.execute(query)).scalars().all()
    opp_query = select(OpportunityRecord).where(OpportunityRecord.status == "active")
    if ibge:
        opp_query = opp_query.where(OpportunityRecord.ibge_code == ibge)
    opps = (await session.execute(opp_query)).scalars().all()
    return (
        [
            {"id": str(r.id), "title": r.title, "type": r.type, "category": r.category, "severity": r.severity}
            for r in insights
        ],
        [
            {"id": str(r.id), "title": r.title, "category": r.category, "priority": r.priority}
            for r in opps
        ],
    )


async def _comparativo_section(client: DataHubClient, codes: list[str]) -> dict:
    # Municípios em paralelo (Fase 8, mesmo padrão da Fase 6): antes, 2 chamadas
    # sequenciais por município (22 × 2) — com o Hub fora, estourava o timeout.
    semaphore = asyncio.Semaphore(8)

    async def _one(code: str) -> dict:
        async with semaphore:
            pop = await _latest(client, code, "population_estimate", fallback_to_history=False)
            gdp = await _latest(client, code, "municipality_gdp", fallback_to_history=False)
        name = next((m["name"] for m in VALE_DO_RIBEIRA_MUNICIPALITIES if m["code"] == code), code)
        return {
            "ibge_code": code,
            "name": name,
            "population": pop["value"] if pop else None,
            "population_period": pop["reference_period"] if pop else None,
            "gdp": gdp["value"] if gdp else None,
            "gdp_period": gdp["reference_period"] if gdp else None,
            "status": "available" if pop and gdp else ("partial" if pop or gdp else "unavailable"),
        }

    rows = list(await asyncio.gather(*(_one(code) for code in codes)))
    with_data = [r for r in rows if r["status"] != "unavailable"]
    summary = (
        f"{len(with_data)} de {len(rows)} municípios com dados de população e/ou PIB; "
        "os demais estão sem observação no Data Hub."
    )
    return {
        "id": "comparativo",
        "title": "Comparativo regional — Vale do Ribeira",
        "status": "partial" if 0 < len(with_data) < len(rows) else ("available" if with_data else "unavailable"),
        "summary": summary,
        "indicators": [],
        "series": {},
        "rows": rows,
        "limitations": ["Ranking só entre municípios com mesmo período de referência."],
    }


async def build_report_content(
    client: DataHubClient, session, template_id: str, ibge_code: str | None, municipalities: list[str] | None
) -> dict:
    """Monta o conteúdo do relatório. Levanta IntelligenceError se o template
    não existir ou faltar município quando obrigatório."""
    from ...core.exceptions import IntelligenceError

    template = REPORT_TEMPLATES.get(template_id)
    if template is None:
        raise IntelligenceError(
            f"Template desconhecido: {template_id!r}.",
            code="unknown_report_template",
            status_code=422,
        )
    if template["requires_municipality"] and not ibge_code:
        raise IntelligenceError(
            f"O template {template_id!r} exige municipality_code.",
            code="municipality_required",
            status_code=422,
        )
    if ibge_code:
        validate_ibge_code(ibge_code)

    codes = municipalities or ([ibge_code] if ibge_code else region_codes(DEFAULT_REGION))
    sections: list[dict] = []
    limitations: list[str] = []

    if template_id == "comparativo-regional":
        sections.append(await _comparativo_section(client, codes))
    else:
        assert ibge_code is not None
        if template_id in {"diagnostico-municipal", "executivo-institucional"}:
            sections.append(await _demografia_section(client, ibge_code))
            sections.append(await _economia_section(client, ibge_code))
            sections.append(await _turismo_section(client, ibge_code))
        elif template_id == "panorama-economico":
            sections.append(await _economia_section(client, ibge_code))
        elif template_id == "panorama-turistico":
            sections.append(await _turismo_section(client, ibge_code))
        elif template_id == "panorama-empresarial":
            sections.append(
                _lacuna_section(
                    "empresas",
                    "Empresas e emprego formal",
                    ["formal_employment", "business_count"],
                    "Empresas/CNAE e emprego formal não existem no catálogo do Hub.",
                    ["CNPJ/Receita Federal", "CAGED/RAIS"],
                )
            )
            sections.append(await _economia_section(client, ibge_code))
        elif template_id == "panorama-educacional":
            sections.append(
                _lacuna_section(
                    "educacao",
                    "Educação",
                    ["school_enrollment", "ideb", "higher_education_enrollment"],
                    "Nenhum indicador educacional no catálogo do Hub (conector INEP existe, mas não publicado).",
                    ["INEP/Censo Escolar", "e-MEC", "Rota Universitária"],
                )
            )
        elif template_id == "panorama-ambiental":
            try:
                geo = await client.get_municipality_geometry(ibge_code)
                area = geo.get("area_km2") if isinstance(geo, dict) else None
            except Exception:
                area = None
            rows = [
                {
                    "indicator": "census_territorial_area",
                    "value": area,
                    "unit": "km2",
                    "reference_period": None,
                    "source": "ribeira-data-hub",
                    "status": "available" if area else "unavailable",
                }
            ]
            sections.append(
                _section(
                    "territorio",
                    "Contexto territorial",
                    rows,
                    {},
                    f"Área territorial de {_fmt(area, 'km2')} km²." if area else "Área territorial não disponível.",
                    ["Área não é uso do solo; clima não é ambiente — sem diagnóstico ambiental conclusivo."],
                )
            )
            sections.append(
                _lacuna_section(
                    "ambiente",
                    "Meio ambiente",
                    ["vegetation_cover", "land_use", "protected_areas", "water_resources", "sanitation_coverage"],
                    "Nenhum indicador ambiental no catálogo do Hub.",
                    ["MapBiomas", "SNUC/ICMBio", "ANA", "SNIS", "Ribeira Sustain"],
                )
            )
        elif template_id == "maturidade-digital":
            sections.append(
                _lacuna_section(
                    "maturidade-digital",
                    "Maturidade digital",
                    ["digital_maturity"],
                    "Maturidade digital por empresa depende do Ribeira Readiness (diagnósticos por empresa).",
                    ["Ribeira Readiness"],
                )
            )
        # oportunidades e executivo ganham seções de contexto
        if template_id == "oportunidades":
            sections.append(await _economia_section(client, ibge_code))
            sections.append(await _turismo_section(client, ibge_code))

    insights, opportunities = await _insights_from_db(session, ibge_code)
    for section in sections:
        limitations.extend(section.get("limitations") or [])

    # Cobertura: available=1, partial=0,5, unavailable=0.
    weights = {"available": 1.0, "partial": 0.5, "unavailable": 0.0}
    coverage = (
        sum(weights.get(s.get("status"), 0.0) for s in sections) / len(sections) if sections else 0.0
    )

    # Resumo executivo montado a partir dos dados — nunca texto inventado.
    available_summaries = [s["summary"] for s in sections if s.get("status") != "unavailable" and s.get("summary")]
    missing = [s["title"] for s in sections if s.get("status") == "unavailable"]
    parts = []
    if ibge_code:
        parts.append(f"Relatório {template['title']} — município {ibge_code}.")
    else:
        parts.append(f"Relatório {template['title']} — Vale do Ribeira ({len(codes)} municípios).")
    if available_summaries:
        parts.append(" ".join(available_summaries))
    if missing:
        parts.append(f"Sem dados para: {', '.join(missing)} — ver seções de lacunas.")
    parts.append(
        f"Insights ativos: {len(insights)}; oportunidades ativas: {len(opportunities)}. "
        f"Cobertura de dados: {coverage * 100:.0f}%."
    )
    executive_summary = " ".join(parts)

    return {
        "template_id": template_id,
        "title": template["title"],
        "municipality_code": ibge_code,
        "municipalities": codes,
        "issued_at": _now().isoformat(),
        "executive_summary": executive_summary,
        "sections": sections,
        "insights": insights,
        "opportunities": opportunities,
        "methodology": METHODOLOGY_REPORTS,
        "sources": ["ribeira-data-hub", "ribeira-intelligence (banco próprio)"],
        "limitations": sorted(set(limitations)),
        "coverage": round(coverage, 4),
    }


async def run_report_generation(engine, client: DataHubClient, report_id: uuid.UUID) -> None:
    """Geração em background (BackgroundTasks): marca processing/completed/failed."""
    session_factory = get_session_factory(engine)
    async with session_factory() as session:
        row = (await session.execute(select(Report).where(Report.id == report_id))).scalar_one_or_none()
        if row is None:
            return
        row.status = "processing"
        await session.commit()
        try:
            content = await build_report_content(
                client, session, row.template_id, row.ibge_code, list(row.municipalities or [])
            )
            row.content = content
            row.coverage = content["coverage"]
            row.limitations = content["limitations"]
            row.status = "completed"
        except Exception as exc:  # falha registrada no relatório, sem perder o registro
            row.status = "failed"
            row.error = str(exc)
        row.finished_at = _now()
        await session.commit()


def report_to_response(row: Report) -> dict:
    return {
        "id": str(row.id),
        "template_id": row.template_id,
        "title": row.title,
        "municipality_code": row.ibge_code,
        "municipalities": list(row.municipalities or []),
        "status": row.status,
        "content": dict(row.content) if row.content else None,
        "coverage": row.coverage,
        "limitations": list(row.limitations or []),
        "error": row.error,
        "created_at": row.created_at,
        "finished_at": row.finished_at,
    }
