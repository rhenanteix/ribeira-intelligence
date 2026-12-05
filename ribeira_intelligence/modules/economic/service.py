"""Economic Intelligence — análise econômica municipal (Fase 2).

Só usa indicadores reais do catálogo do Hub (PIB, PIB per capita, VAB setorial,
população). Emprego formal, admissões/desligamentos e empresas NÃO existem no
catálogo: as seções correspondentes retornam ``unavailable`` com as fontes
necessárias (CAGED/RAIS/CNPJ), nunca valores inventados.

Métricas: variação %, crescimento acumulado, CAGR, participação setorial e HHI
de concentração (escala 0–10000; <1500 baixa, 1500–2500 moderada, >2500 alta
concentração — limiares convencionais, documentados como tais).
Quociente locacional: NÃO calculado — não há dado de referência compatível
(estado/país) no catálogo; a limitação é registrada.
"""

from __future__ import annotations

from datetime import datetime, timezone

from ...clients.data_hub.client import DataHubClient
from ...domain.entities import validate_ibge_code
from ...domain.indicators import (
    ECONOMIC_INDICATORS,
    GVA_INDICATORS,
    UNAVAILABLE_INDICATORS,
    get_indicator_meta,
)
from ...schemas import (
    EconomicOpportunitiesResponse,
    EconomicOverviewResponse,
    EconomicTrendsResponse,
    IndicatorValue,
    Opportunity,
    SectorShare,
    SeriesAnalysis,
    SourceInfo,
    UnavailableIndicator,
    UnavailableSectionResponse,
)
from ..analytics import analyze_series, pearson, spearman
from ..normalize import extract_list, parse_history_point, parse_indicator

METHODOLOGY_ECONOMIC = (
    "Análise econômica a partir dos indicadores do Ribeira Data Hub (IBGE, "
    "tabela 5938 para PIB/VAB). Valores monetários nominais, sem deflação. "
    "Participação setorial = VAB do setor / soma dos VABs. HHI = soma dos "
    "quadrados das participações (0–100). Oportunidades são hipóteses com "
    "evidências, nunca recomendações de investimento."
)

_GVA_SECTOR_NAMES = {
    "agriculture_gva": "Agropecuária",
    "industry_gva": "Indústria",
    "services_gva": "Serviços",
    "public_administration_gva": "Administração pública",
}

_EMPLOYMENT_UNAVAILABLE = ["formal_employment", "admissions", "dismissals", "employment_balance"]
_BUSINESS_UNAVAILABLE = ["number_of_businesses", "business_openings", "business_closures", "cnae_distribution"]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _source() -> SourceInfo:
    return SourceInfo(source="ribeira-data-hub", retrieved_at=_now())


def _unavailable_list(codes: list[str]) -> list[UnavailableIndicator]:
    out: list[UnavailableIndicator] = []
    for item in UNAVAILABLE_INDICATORS:
        if item["code"] in codes:
            out.append(
                UnavailableIndicator(
                    code=str(item["code"]),
                    name=str(item.get("name")),
                    reason=str(item.get("reason")),
                    required_sources=[str(s) for s in item.get("required_sources", [])],
                    note=str(item.get("note")) if item.get("note") else None,
                )
            )
    return out


def _numeric(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


async def _fetch_latest(
    client: DataHubClient, ibge_code: str
) -> dict[str, IndicatorValue]:
    """Última observação por indicador (maior período de referência)."""
    payload = await client.get_municipality_indicators(ibge_code)
    latest: dict[str, IndicatorValue] = {}
    for raw in extract_list(payload):
        parsed = IndicatorValue(**parse_indicator(raw, ibge_code))
        current = latest.get(parsed.indicator)
        if current is None or (parsed.reference_period or "") >= (current.reference_period or ""):
            latest[parsed.indicator] = parsed
    return latest


async def _fetch_history(
    client: DataHubClient, indicator: str, ibge_code: str
) -> list[tuple[str | None, float | int | None]]:
    payload = await client.get_indicator_history(indicator, territory=ibge_code, limit=1000)
    return [
        (parse_history_point(raw)["period"], parse_history_point(raw)["value"])
        for raw in extract_list(payload)
    ]


def _sector_shares(latest: dict[str, IndicatorValue]) -> tuple[list[SectorShare], float | None, str | None]:
    shares: list[SectorShare] = []
    total = 0.0
    values: dict[str, float] = {}
    for code in GVA_INDICATORS:
        value = _numeric(latest[code].value) if code in latest else None
        if value is not None:
            values[code] = value
            total += value
    for code in GVA_INDICATORS:
        if code in values:
            shares.append(
                SectorShare(
                    sector=_GVA_SECTOR_NAMES[code],
                    indicator=code,
                    value=values[code],
                    share_percent=round(values[code] / total * 100.0, 2) if total else None,
                    reference_period=latest[code].reference_period,
                )
            )
    if not shares or total == 0:
        return shares, None, None
    hhi = round(sum((s.share_percent or 0.0) ** 2 for s in shares), 2)
    if hhi < 1500:
        interpretation = "baixa concentração setorial"
    elif hhi <= 2500:
        interpretation = "concentração setorial moderada"
    else:
        interpretation = "alta concentração setorial"
    return shares, hhi, interpretation


async def get_overview(client: DataHubClient, ibge_code: str) -> EconomicOverviewResponse:
    validate_ibge_code(ibge_code)
    latest = await _fetch_latest(client, ibge_code)
    shares, hhi, hhi_interpretation = _sector_shares(latest)
    limitations = [
        "Valores monetários nominais: sem deflação (sem índice de preços no catálogo).",
        "Quociente locacional não calculado: sem dado de referência compatível (estado/país) no catálogo.",
    ]
    unavailable = _unavailable_list(_EMPLOYMENT_UNAVAILABLE + _BUSINESS_UNAVAILABLE)
    if not shares:
        limitations.append("Sem VAB setorial disponível: participação e HHI indisponíveis.")
    return EconomicOverviewResponse(
        ibge_code=ibge_code,
        indicators=[latest[code] for code in ECONOMIC_INDICATORS if code in latest],
        gdp=_numeric(latest["municipality_gdp"].value) if "municipality_gdp" in latest else None,
        gdp_per_capita=_numeric(latest["municipality_gdp_per_capita"].value)
        if "municipality_gdp_per_capita" in latest
        else None,
        population=_numeric(latest["population_estimate"].value) if "population_estimate" in latest else None,
        sector_shares=shares,
        hhi=hhi,
        hhi_interpretation=hhi_interpretation,
        methodology=METHODOLOGY_ECONOMIC,
        limitations=limitations,
        unavailable=unavailable,
        source=_source(),
    )


async def get_employment(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(_EMPLOYMENT_UNAVAILABLE),
        limitations=[
            "Emprego formal, admissões, desligamentos e saldo não existem no catálogo do Data Hub.",
            "A integração CAGED/RAIS é a Fase 08 planejada do Hub; sem ela, nenhuma métrica de emprego pode ser calculada.",
        ],
        source=_source(),
    )


async def get_businesses(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(_BUSINESS_UNAVAILABLE),
        limitations=[
            "Quantidade de empresas, aberturas, encerramentos e distribuição por CNAE não existem no catálogo do Data Hub.",
            "Sem fonte empresarial, não é possível medir formalização, evolução de empresas ou mercados pouco atendidos.",
        ],
        source=_source(),
    )


async def get_sectors(client: DataHubClient, ibge_code: str) -> EconomicOverviewResponse:
    """Distribuição setorial (VAB) — reaproveita o overview econômico."""
    return await get_overview(client, ibge_code)


async def get_trends(client: DataHubClient, ibge_code: str) -> EconomicTrendsResponse:
    validate_ibge_code(ibge_code)
    analyses: list[SeriesAnalysis] = []
    series_by_indicator: dict[str, list[tuple[str, float]]] = {}
    for code in ["municipality_gdp", "municipality_gdp_per_capita", "population_estimate"]:
        points = await _fetch_history(client, code, ibge_code)
        meta = get_indicator_meta(code)
        analysis = analyze_series(code, points, unit=meta["unit"] if meta else None)
        analyses.append(SeriesAnalysis(**analysis))
        series_by_indicator[code] = [
            (p, float(v)) for p, v in points if p is not None and isinstance(v, (int, float))
        ]
    correlation: dict | None = None
    gdp = dict(series_by_indicator["municipality_gdp"])
    pop = dict(series_by_indicator["population_estimate"])
    common = sorted(set(gdp) & set(pop))
    if len(common) >= 3:
        x = [gdp[p] for p in common]
        y = [pop[p] for p in common]
        correlation = {
            "indicators": ["municipality_gdp", "population_estimate"],
            "common_periods": common,
            "observations": len(common),
            "pearson": pearson(x, y),
            "spearman": spearman(x, y),
            "warning": "Correlação não implica causalidade: descreve apenas a associação entre as séries.",
        }
    return EconomicTrendsResponse(ibge_code=ibge_code, analyses=analyses, correlation_gdp_population=correlation, source=_source())


async def get_opportunities(client: DataHubClient, ibge_code: str) -> EconomicOpportunitiesResponse:
    validate_ibge_code(ibge_code)
    overview = await get_overview(client, ibge_code)
    opportunities: list[Opportunity] = []
    limitations = list(overview.limitations)
    if overview.hhi is not None and overview.hhi > 2500 and overview.sector_shares:
        top = max(overview.sector_shares, key=lambda s: s.share_percent or 0.0)
        opportunities.append(
            Opportunity(
                id="diversificacao-setorial",
                category="economic",
                title="Hipótese: diversificação da base econômica",
                description=(
                    f"Alta concentração setorial (HHI {overview.hhi:.0f}): o setor "
                    f"{top.sector} responde por {top.share_percent:.1f}% do VAB. "
                    "A dependência de um setor amplia a exposição a choques setoriais."
                ),
                evidence=[f"HHI do VAB setorial: {overview.hhi:.0f} (> 2500 = alta concentração).",
                          f"Maior setor: {top.sector} ({top.share_percent:.1f}% do VAB)."],
                indicators=[s.indicator for s in overview.sector_shares],
                priority="medium",
                limitations=["Sem dados de empresas/CNAE, não é possível identificar quais segmentos diversificariam a economia."],
            )
        )
    if overview.sector_shares:
        agri = next((s for s in overview.sector_shares if s.indicator == "agriculture_gva"), None)
        if agri is not None and (agri.share_percent or 0.0) > 40:
            opportunities.append(
                Opportunity(
                    id="valor-agropecuaria",
                    category="economic",
                    title="Hipótese: agregação de valor à produção agropecuária",
                    description=(
                        f"A agropecuária responde por {agri.share_percent:.1f}% do VAB. "
                        "Há espaço para investigar cadeias de beneficiamento e comercialização — "
                        "a confirmar com dados de empresas e de produção, hoje indisponíveis."
                    ),
                    evidence=[f"Participação da agropecuária no VAB: {agri.share_percent:.1f}% (referência: {agri.reference_period})."],
                    indicators=["agriculture_gva"],
                    priority="low",
                    limitations=["Hipótese baseada só no VAB; sem dados de empresas, emprego ou produção por cultura."],
                )
            )
    if not opportunities:
        limitations.append("Sem evidências suficientes nas séries disponíveis para formular hipóteses de oportunidade.")
    return EconomicOpportunitiesResponse(
        ibge_code=ibge_code, opportunities=opportunities, limitations=limitations, source=_source()
    )
