"""Análise transversal de lacunas (Fase 3): por município, o que existe vs o
que falta em cada dimensão — turismo, empresas e economia.

A cobertura é a fração de indicadores da dimensão com dados no Hub. As fontes
prioritárias são ordenadas pelo que desbloquearia mais análises: Cadastur
detalhado e inventários municipais (turismo), CAGED/RAIS + CNPJ (empresas e
emprego), Ribeira Readiness (maturidade digital e capacitação).
"""

from __future__ import annotations

from datetime import datetime, timezone

from ...clients.data_hub.client import DataHubClient
from ...domain.entities import validate_ibge_code
from ...domain.indicators import (
    ECONOMIC_INDICATORS,
    EDUCATION_UNAVAILABLE_CODES,
    ENVIRONMENTAL_UNAVAILABLE_CODES,
    TOURISM_INDICATORS,
    UNAVAILABLE_INDICATORS,
)
from ...schemas import GapAnalysisResponse, GapDimension, SourceInfo, UnavailableIndicator
from ..business.service import _BUSINESS_UNAVAILABLE
from ..normalize import extract_list, parse_indicator
from ..tourism.service import _TOURISM_UNAVAILABLE

METHODOLOGY_GAPS = (
    "Lacuna de informação = indicador previsto no spec sem fonte no catálogo "
    "do Data Hub, ou indicador do catálogo sem observação para o município. "
    "Cobertura = indicadores com dados / indicadores da dimensão. Prioridade "
    "das fontes: o que desbloqueia mais análises primeiro."
)

_ECONOMIC_UNAVAILABLE = ["formal_employment", "admissions", "dismissals", "employment_balance"]


def _now() -> datetime:
    return datetime.now(timezone.utc)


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


def _dimension(name: str, present: set[str], expected: list[str], missing_codes: list[str], priority_sources: list[str]) -> GapDimension:
    available = [code for code in expected if code in present]
    total = len(expected) + len(missing_codes)
    coverage = round(len(available) / total, 2) if total else None
    return GapDimension(
        dimension=name,
        available=available,
        missing=_unavailable_list(missing_codes),
        coverage=coverage,
        priority_sources=priority_sources,
    )


async def get_gaps(client: DataHubClient, ibge_code: str) -> GapAnalysisResponse:
    validate_ibge_code(ibge_code)
    payload = await client.get_municipality_indicators(ibge_code)
    present: set[str] = set()
    for raw in extract_list(payload):
        parsed = parse_indicator(raw, ibge_code)
        if parsed["value"] is not None:
            present.add(parsed["indicator"])
    dimensions = [
        _dimension(
            "tourism",
            present,
            TOURISM_INDICATORS,
            _TOURISM_UNAVAILABLE,
            ["Cadastur (detalhado)", "Inventários municipais", "Pesquisas próprias via QR Code", "Ribeira Explore", "Ribeira Events"],
        ),
        _dimension(
            "business",
            present,
            [],
            _BUSINESS_UNAVAILABLE,
            ["Receita Federal (CNPJ)", "RAIS", "Ribeira Readiness"],
        ),
        _dimension(
            "economic",
            present,
            ECONOMIC_INDICATORS,
            _ECONOMIC_UNAVAILABLE,
            ["CAGED", "RAIS"],
        ),
        _dimension(
            "education",
            present,
            [],
            EDUCATION_UNAVAILABLE_CODES,
            ["INEP (Censo Escolar)", "INEP (IDEB)", "INEP (Censo da Educação Superior)", "e-MEC", "Rota Universitária"],
        ),
        _dimension(
            "environmental",
            present,
            [],
            ENVIRONMENTAL_UNAVAILABLE_CODES,
            ["MapBiomas", "SNUC / ICMBio", "ANA", "SNIS", "INMET", "Ribeira Sustain"],
        ),
    ]
    return GapAnalysisResponse(
        ibge_code=ibge_code,
        dimensions=dimensions,
        methodology=METHODOLOGY_GAPS,
        limitations=[
            "Cobertura mede presença de indicadores, não qualidade ou atualidade dos dados.",
            "A dimensão empresarial não tem nenhum indicador no catálogo: a cobertura é 0 até haver fonte empresarial.",
            "As dimensões educacional e ambiental também não têm nenhum indicador no catálogo: cobertura 0 até INEP/INMET serem publicados ou MapBiomas/SNUC/ANA/SNIS integrados.",
        ],
        source=SourceInfo(source="ribeira-data-hub", retrieved_at=_now()),
    )
