"""Education Intelligence — inteligência educacional regional (Fase 5).

Auditoria (ver docs/EDUCATION_INTELLIGENCE.md): ZERO indicadores
educacionais no catálogo do Hub (19 datasets: demográficos, econômicos,
Cadastur e geometrias). O conector INEP existe no código do Hub
(``inep_education``, CKAN dadosabertos.inep.gov.br, datasets school_census,
enem_microdata, ideb, higher_education_census, basic_education_assessment,
school_infrastructure, teacher_census, tabela domain.education_inep), mas
NÃO está no catálogo DATASETS nem é exposto por nenhum endpoint da API do
Hub — ou seja, não há contrato consumível. O CSV mock education_inep.csv do
Hub não faz parte do catálogo nem da API e não é usado.

Por isso cada endpoint retorna disponibilidade, cobertura, indicadores
ausentes e fontes necessárias — nunca valor inventado ou 0. O overview traz
o único contexto real disponível (população estimada) e o contrato esperado
da integração futura com a Rota Universitária.
"""

from __future__ import annotations

from datetime import datetime, timezone

from ...clients.data_hub.client import DataHubClient
from ...domain.entities import validate_ibge_code
from ...domain.indicators import (
    EDUCATION_UNAVAILABLE_CODES,
    UNAVAILABLE_INDICATORS,
)
from ...schemas import (
    EconomicOpportunitiesResponse,
    EducationOverviewResponse,
    EducationSkillsGapResponse,
    IndicatorValue,
    SourceInfo,
    UnavailableIndicator,
    UnavailableSectionResponse,
)
from ..normalize import extract_list, parse_indicator

METHODOLOGY_EDUCATION = (
    "Inteligência educacional a partir do Ribeira Data Hub. Auditoria da Fase 5: "
    "nenhum indicador educacional no catálogo do Hub (19 datasets verificados) — "
    "por isso instituições, cursos, matrículas, IDEB e oferta de qualificação são "
    "retornados como indisponíveis, com as fontes necessárias. O conector INEP "
    "existe no código do Hub, mas não está publicado no catálogo nem na API; "
    "publicá-lo é o que desbloquearia a dimensão. O único dado real no overview "
    "é a população estimada (IBGE), usada só como contexto de escala."
)

PRIORITY_SOURCES_EDUCATION = [
    "INEP (Censo Escolar)",
    "INEP (IDEB)",
    "INEP (Censo da Educação Superior)",
    "e-MEC",
    "Rota Universitária (oportunidades educacionais)",
]

ROTA_UNIVERSITARIA_CONTRACT = {
    "status": "planned",
    "project": "agente-busca-vestibular (Rota Universitária)",
    "description": (
        "Integração futura, sem dados consumidos ainda: o Intelligence leria "
        "oportunidades educacionais (vestibulares, ENEM, SISU, ProUni, FIES, "
        "editais) por município, instituição e prazo — nunca escreveria na agenda."
    ),
    "expected_fields": [
        "municipality_code",
        "institution",
        "opportunity_type",
        "title",
        "deadline",
        "link",
        "status",
    ],
    "expected_endpoints": ["GET /api/v1/education/{ibge}/opportunities (Rota Universitária)"],
    "note": (
        "Sem API/contrato definido no projeto Rota Universitária, nenhum dado "
        "do agente-busca-vestibular é consumido. A integração depende de "
        "autorização e de um contrato explícito."
    ),
}

_EDUCATION_LIMITATIONS = [
    "Nenhum indicador educacional no catálogo do Data Hub: instituições, cursos, matrículas e IDEB indisponíveis.",
    "O conector INEP existe no código do Hub, mas sem publicação no catálogo/API não há contrato consumível.",
    "O CSV mock education_inep.csv do Hub não faz parte do catálogo nem da API e não é usado como dado real.",
    "Nenhum diagnóstico educacional conclusivo é produzido sem dados.",
]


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


async def _population(client: DataHubClient, ibge_code: str) -> IndicatorValue | None:
    """População estimada — único contexto real disponível no overview."""
    payload = await client.get_municipality_indicators(ibge_code)
    for raw in extract_list(payload):
        parsed = parse_indicator(raw, ibge_code)
        if parsed["indicator"] == "population_estimate" and parsed["value"] is not None:
            return IndicatorValue(**parsed)
    return None


async def get_overview(client: DataHubClient, ibge_code: str) -> EducationOverviewResponse:
    validate_ibge_code(ibge_code)
    population = await _population(client, ibge_code)
    return EducationOverviewResponse(
        ibge_code=ibge_code,
        status="unavailable",
        population=population,
        education_coverage=0.0,
        methodology=METHODOLOGY_EDUCATION,
        limitations=list(_EDUCATION_LIMITATIONS),
        unavailable=_unavailable_list(EDUCATION_UNAVAILABLE_CODES),
        priority_sources=list(PRIORITY_SOURCES_EDUCATION),
        rota_universitaria=dict(ROTA_UNIVERSITARIA_CONTRACT),
        source=_source(),
    )


async def get_institutions(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(["institutions_count", "courses_offered"]),
        limitations=list(_EDUCATION_LIMITATIONS)
        + ["Sem contagem de instituições ou cursos: sem distribuição territorial da oferta de ensino."],
        source=_source(),
    )


async def get_courses(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(
            ["technical_courses", "courses_offered", "higher_education_enrollment"]
        ),
        limitations=list(_EDUCATION_LIMITATIONS)
        + ["Sem oferta de cursos técnicos ou superiores registrada: sem relação formação-demanda."],
        source=_source(),
    )


async def get_opportunities(client: DataHubClient, ibge_code: str) -> EconomicOpportunitiesResponse:
    """Oportunidades educacionais: sem evidência, lista vazia — nunca hipótese inventada."""
    validate_ibge_code(ibge_code)
    return EconomicOpportunitiesResponse(
        ibge_code=ibge_code,
        opportunities=[],
        limitations=list(_EDUCATION_LIMITATIONS)
        + [
            "Sem instituições, cursos ou prazos no Hub, nenhuma oportunidade educacional pode ser formulada.",
            "A Rota Universitária (vestibulares, ENEM, SISU, ProUni, FIES, editais) é a fonte prevista — integração planejada, sem dados consumidos ainda.",
        ],
        source=_source(),
    )


async def get_skills_gap(client: DataHubClient, ibge_code: str) -> EducationSkillsGapResponse:
    """Lacuna de qualificação: exige oferta E demanda — faltam os dois lados.

    O gap nunca é estimado a partir de um lado só: sem oferta de cursos e
    sem demanda profissional (emprego/CNAE, também indisponíveis), os dois
    lados são null com os motivos explícitos.
    """
    validate_ibge_code(ibge_code)
    return EducationSkillsGapResponse(
        ibge_code=ibge_code,
        status="unavailable",
        supply_side={
            "status": "unavailable",
            "indicators": None,
            "reason": "not_in_data_hub_catalog",
            "required_sources": ["INEP (Censo Escolar)", "e-MEC", "Censo da Educação Superior"],
            "note": "Oferta de formação (cursos técnicos e superiores) sem fonte no catálogo.",
        },
        demand_side={
            "status": "unavailable",
            "indicators": None,
            "reason": "not_in_data_hub_catalog",
            "required_sources": ["CAGED", "RAIS", "Receita Federal (CNPJ)"],
            "note": "Demanda profissional (emprego formal e CNAE) também sem fonte no catálogo.",
        },
        methodology=(
            "Lacuna de qualificação = oferta de formação comparada à demanda "
            "profissional do município. O cálculo exige os dois lados com "
            "período e metodologia compatíveis; sem um deles, o gap é "
            "indisponível — nunca estimado."
        ),
        limitations=list(_EDUCATION_LIMITATIONS)
        + [
            "O lado da demanda depende de emprego/CNAE, também indisponíveis (CAGED/RAIS, Fase 08 do Hub).",
            "Nenhum gap de qualificação é apresentado sem os dois lados.",
        ],
        unavailable=_unavailable_list(
            ["technical_courses", "courses_offered", "formal_employment", "cnae_distribution"]
        ),
        source=_source(),
    )
