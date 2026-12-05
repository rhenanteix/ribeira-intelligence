"""Business Intelligence — inteligência empresarial municipal (Fase 3).

O que EXISTE para analisar: distribuição setorial do VAB e concentração (HHI)
da Fase 2, evolução do PIB e oferta turística registrada (Cadastur). O que NÃO
existe no catálogo do Hub — nº de empresas, CNAE, presença/maturidade digital,
formalização e capacitação — retorna ``unavailable`` com as fontes necessárias.

Dados empresariais: só agregados, sem identificação de participantes (não há
dado por empresa no catálogo; quando houver, os comparativos devem usar
agregados e controles contra identificação).

Integração futura com o Ribeira Readiness (contrato documentado em
``docs/TOURISM_INTELLIGENCE.md``): o Readiness aplica os diagnósticos de
maturidade digital por empresa; o Intelligence consome apenas os resultados
consolidados — nunca os diagnósticos individuais.
"""

from __future__ import annotations

from datetime import datetime, timezone

from ...clients.data_hub.client import DataHubClient
from ...core.exceptions import DataHubError
from ...domain.entities import validate_ibge_code
from ...domain.indicators import UNAVAILABLE_INDICATORS
from ...schemas import (
    BusinessMarketGapsResponse,
    BusinessOverviewResponse,
    Opportunity,
    SourceInfo,
    UnavailableIndicator,
    UnavailableSectionResponse,
)
from ..economic.service import get_overview as get_economic_overview
from ..tourism.service import get_supply as get_tourism_supply

METHODOLOGY_BUSINESS = (
    "Inteligência empresarial a partir dos dados que existem no Data Hub: "
    "distribuição setorial do VAB (proxy da estrutura econômica — NÃO é "
    "distribuição de empresas por CNAE), HHI de concentração setorial e "
    "evolução do PIB. Empresas, CNAE, presença digital, formalização e "
    "capacitação não têm fonte no catálogo e são retornados como "
    "indisponíveis. Oportunidades são hipóteses com evidências, nunca "
    "recomendações de investimento."
)

_BUSINESS_UNAVAILABLE = [
    "number_of_businesses",
    "business_openings",
    "business_closures",
    "cnae_distribution",
    "digital_presence",
    "digital_maturity_index",
    "formalization_rate",
]

_SEGMENTS_UNAVAILABLE = ["number_of_businesses", "cnae_distribution"]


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


async def get_overview(client: DataHubClient, ibge_code: str) -> BusinessOverviewResponse:
    validate_ibge_code(ibge_code)
    economic = await get_economic_overview(client, ibge_code)
    return BusinessOverviewResponse(
        ibge_code=ibge_code,
        sector_shares=economic.sector_shares,
        hhi=economic.hhi,
        hhi_interpretation=economic.hhi_interpretation,
        gdp=economic.gdp,
        population=economic.population,
        methodology=METHODOLOGY_BUSINESS,
        limitations=list(economic.limitations)
        + [
            "Sem nº de empresas/CNAE, não é possível medir formalização, evolução de empresas ou mercados pouco atendidos.",
            "Sem diagnósticos do Ribeira Readiness, não há maturidade digital agregada.",
        ],
        unavailable=_unavailable_list(_BUSINESS_UNAVAILABLE),
        source=_source(),
    )


async def get_segments(client: DataHubClient, ibge_code: str) -> BusinessOverviewResponse:
    """Distribuição por segmento: VAB setorial como proxy, com a limitação explícita."""
    overview = await get_overview(client, ibge_code)
    overview.limitations = [
        "Segmentos aqui são setores do VAB (valor adicionado), NÃO empresas por CNAE: um setor pode ter poucas empresas e muito VAB, ou o inverso.",
        "A distribuição por CNAE depende da Receita Federal (CNPJ)/RAIS, fora do catálogo.",
    ] + overview.limitations
    overview.unavailable = _unavailable_list(_SEGMENTS_UNAVAILABLE)
    return overview


async def get_digital_maturity(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(["digital_presence", "digital_maturity_index"]),
        limitations=[
            "Maturidade digital agregada depende de diagnósticos por empresa — competência do Ribeira Readiness, ainda sem integração.",
            "Contrato esperado: o Readiness aplica os diagnósticos; o Intelligence analisa apenas resultados consolidados (ver docs/TOURISM_INTELLIGENCE.md).",
            "Nenhuma maturidade é estimada a partir do VAB ou de prestadores Cadastur.",
        ],
        source=_source(),
    )


async def get_market_gaps(client: DataHubClient, ibge_code: str) -> BusinessMarketGapsResponse:
    validate_ibge_code(ibge_code)
    economic = await get_economic_overview(client, ibge_code)
    gaps: list[Opportunity] = []
    limitations = list(economic.limitations)
    if economic.hhi is not None and economic.hhi > 2500 and economic.sector_shares:
        top = max(economic.sector_shares, key=lambda s: s.share_percent or 0.0)
        gaps.append(
            Opportunity(
                id="mercado-concentrado",
                category="market_gap",
                title="Hipótese: mercado concentrado em um setor",
                description=(
                    f"HHI {economic.hhi:.0f} (alta concentração): {top.sector} responde por "
                    f"{top.share_percent:.1f}% do VAB. Setores com baixa participação no VAB "
                    "podem indicar mercados pouco atendidos — a confirmar com dados de empresas/CNAE."
                ),
                evidence=[f"HHI do VAB setorial: {economic.hhi:.0f} (> 2500 = alta concentração)."],
                indicators=[s.indicator for s in economic.sector_shares],
                priority="medium",
                limitations=["Sem CNAE, não é possível dizer quais segmentos estão pouco atendidos."],
            )
        )
    try:
        supply = await get_tourism_supply(client, ibge_code)
        acc = next((c for c in supply.categories if c.indicator == "registered_accommodation_providers"), None)
        if acc is not None and acc.value == 0 and supply.total_providers:
            gaps.append(
                Opportunity(
                    id="hospedagem-ausente",
                    category="market_gap",
                    title="Hipótese: ausência de hospedagem formal registrada",
                    description=(
                        "Há prestadores turísticos registrados, mas nenhum de hospedagem. "
                        "Pode indicar mercado pouco atendido em hospedagem — a confirmar com inventário municipal."
                    ),
                    evidence=["Prestadores de hospedagem registrados (Cadastur): 0."],
                    indicators=["registered_accommodation_providers"],
                    priority="low",
                    limitations=["Zero no Cadastur pode ser sub-registro; sem demanda, não se mede o tamanho do mercado."],
                )
            )
    except DataHubError:
        limitations.append("Oferta turística não pôde ser consultada para cruzar lacunas de mercado.")
    if not gaps:
        limitations.append("Sem evidências suficientes para identificar lacunas de mercado; sem dados de empresas/CNAE, mercados pouco atendidos não podem ser medidos.")
    return BusinessMarketGapsResponse(
        ibge_code=ibge_code,
        gaps=gaps,
        methodology=METHODOLOGY_BUSINESS,
        limitations=limitations,
        unavailable=_unavailable_list(_BUSINESS_UNAVAILABLE),
        source=_source(),
    )


async def get_opportunities(client: DataHubClient, ibge_code: str) -> BusinessMarketGapsResponse:
    """Oportunidades empresariais: as lacunas de mercado, com a mesma base de evidências."""
    return await get_market_gaps(client, ibge_code)


async def get_training_needs(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(["training_needs_index", "formal_employment", "digital_maturity_index"]),
        limitations=[
            "Necessidades de capacitação dependem de diagnóstico por empresa (Readiness) e de dados de emprego (CAGED/RAIS) — ambos fora do catálogo.",
            "Sem essas fontes, nenhuma necessidade de qualificação é inferida a partir do VAB.",
        ],
        source=_source(),
    )
