"""Tourism Intelligence — inteligência turística municipal (Fase 3).

Só usa o que existe de verdade no catálogo do Hub: as 4 contagens Cadastur
(MTUR, mensais, unidade ``providers``) e os indicadores demográficos/
econômicos já disponíveis. Mais o resumo do Hub (``tourism/summary``), que
lê ``silver.tourism_providers`` — tabela alimentada pelo conector Cadastur,
cujo ``collect()`` é um stub no Hub; lista vazia é tratada como dado
indisponível, nunca como zero prestadores.

Regras do spec §9, aplicadas aqui:
- demanda observada, interesse digital e fluxo registrado são três coisas
  diferentes — e nenhuma tem fonte no catálogo. Nenhuma é estimada a partir
  da oferta (nº de prestadores) nem de buscas/cliques.
- Sem dados suficientes, cada endpoint retorna disponibilidade, cobertura,
  indicadores ausentes e fontes necessárias — nunca valor inventado ou 0.
- Sazonalidade só com série mensal elegível (critério documentado abaixo).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ...clients.data_hub.client import DataHubClient
from ...core.exceptions import DataHubError
from ...domain.entities import validate_ibge_code
from ...domain.indicators import (
    TOURISM_CATEGORY_INDICATORS,
    TOURISM_INDICATORS,
    UNAVAILABLE_INDICATORS,
    get_indicator_meta,
)
from ...schemas import (
    IndicatorValue,
    Opportunity,
    ProviderCategory,
    SeriesAnalysis,
    SourceInfo,
    TourismAccommodationResponse,
    TourismDemandResponse,
    TourismOpportunitiesResponse,
    TourismOverviewResponse,
    TourismSeasonalityResponse,
    TourismSupplyResponse,
    UnavailableIndicator,
    UnavailableSectionResponse,
)
from ..analytics import analyze_series
from ..normalize import extract_list, parse_history_point, parse_indicator

METHODOLOGY_TOURISM = (
    "Inteligência turística a partir do Ribeira Data Hub: contagens Cadastur "
    "(MTUR, mensais, prestadores cadastrados) e, quando disponível, o resumo "
    "de prestadores do Hub (silver.tourism_providers). Prestadores por 1.000 "
    "habitantes = total de prestadores / população estimada × 1000. "
    "Participação por categoria = categoria / total de prestadores. Demanda, "
    "perfil do visitante, gastos, ocupação e satisfação NÃO têm fonte no "
    "catálogo e são retornados como indisponíveis — nunca estimados."
)

# Sazonalidade: o Cadastur é mensal, então a série precisa de pelo menos 12
# observações mensais distintas (um ciclo anual completo) para falar de
# sazonalidade. Séries anuais (ex.: 2022, 2023, 2024) não são elegíveis.
SEASONALITY_MIN_MONTHLY_POINTS = 12

_CATEGORY_NAMES = {
    "registered_accommodation_providers": "Hospedagem",
    "registered_food_service_providers": "Alimentação",
    "registered_travel_agencies": "Agências de viagem",
}

_TOURISM_UNAVAILABLE = [
    "hotel_occupancy_rate",
    "accommodation_capacity",
    "visitor_count",
    "digital_interest",
    "visitor_origin",
    "visitor_profile",
    "average_stay",
    "visitor_spending",
    "visitor_satisfaction",
    "tourism_events",
    "attractions_inventory",
    "tour_guides",
    "tourism_sustainability",
]

_DEMAND_UNAVAILABLE = ["visitor_count", "digital_interest", "visitor_profile", "visitor_origin", "average_stay", "visitor_spending"]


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


async def _fetch_latest(client: DataHubClient, ibge_code: str) -> dict[str, IndicatorValue]:
    """Última observação por indicador (maior período de referência)."""
    payload = await client.get_municipality_indicators(ibge_code)
    latest: dict[str, IndicatorValue] = {}
    for raw in extract_list(payload):
        parsed = IndicatorValue(**parse_indicator(raw, ibge_code))
        current = latest.get(parsed.indicator)
        if current is None or (parsed.reference_period or "") >= (current.reference_period or ""):
            latest[parsed.indicator] = parsed
    return latest


async def _fetch_providers_detail(client: DataHubClient, ibge_code: str) -> list[dict[str, Any]] | None:
    """Linhas de silver.tourism_providers via /tourism/summary do Hub.

    Retorna None quando o endpoint não responde (ex.: 404) — o chamador trata
    como detalhe indisponível, sem falhar o overview. Lista vazia significa
    tabela vazia no Hub (o conector Cadastur tem collect() vazio) e também é
    tratada como indisponível, nunca como zero prestadores.
    """
    try:
        payload = await client.get_tourism_summary(ibge_code)
    except DataHubError:
        return None
    if isinstance(payload, dict) and isinstance(payload.get("providers"), list):
        return [p for p in payload["providers"] if isinstance(p, dict)]
    return extract_list(payload)


def _categories(
    latest: dict[str, IndicatorValue], population: float | None
) -> tuple[list[ProviderCategory], float | None, float | None]:
    total = _numeric(latest["registered_tourism_providers"].value) if "registered_tourism_providers" in latest else None
    categories: list[ProviderCategory] = []
    for code in TOURISM_CATEGORY_INDICATORS:
        value = _numeric(latest[code].value) if code in latest else None
        categories.append(
            ProviderCategory(
                indicator=code,
                category=_CATEGORY_NAMES[code],
                value=value,
                share_percent=round(value / total * 100.0, 2) if value is not None and total else None,
                per_1000_residents=round(value / population * 1000.0, 2)
                if value is not None and population
                else None,
                reference_period=latest[code].reference_period if code in latest else None,
                status="available" if value is not None else "unavailable",
            )
        )
    per_1000 = round(total / population * 1000.0, 2) if total is not None and population else None
    return categories, total, per_1000


async def _supply_data(client: DataHubClient, ibge_code: str) -> dict[str, Any]:
    validate_ibge_code(ibge_code)
    latest = await _fetch_latest(client, ibge_code)
    population = _numeric(latest["population_estimate"].value) if "population_estimate" in latest else None
    categories, total, per_1000 = _categories(latest, population)
    detail = await _fetch_providers_detail(client, ibge_code)
    limitations = [
        "Cadastur conta prestadores cadastrados, não capacidade (leitos/quartos) nem ocupação.",
        "O conector Cadastur do Hub tem collect() vazio (stub): a tabela de prestadores detalhados pode estar vazia mesmo com o endpoint existindo.",
    ]
    if total is None:
        limitations.append("Sem contagem total de prestadores: participação por categoria e prestadores por 1.000 habitantes indisponíveis.")
    if detail is None:
        limitations.append("Resumo detalhado de prestadores (/tourism/summary) não respondeu: sem desagregação por prestador.")
    elif not detail:
        limitations.append("Tabela silver.tourism_providers vazia no Hub: sem prestadores detalhados.")
    return {
        "latest": latest,
        "population": population,
        "categories": categories,
        "total": total,
        "per_1000": per_1000,
        "detail_count": len(detail) if detail is not None else None,
        "limitations": limitations,
    }


async def get_overview(client: DataHubClient, ibge_code: str) -> TourismOverviewResponse:
    data = await _supply_data(client, ibge_code)
    latest = data["latest"]
    return TourismOverviewResponse(
        ibge_code=ibge_code,
        indicators=[latest[code] for code in TOURISM_INDICATORS if code in latest],
        total_providers=data["total"],
        providers_per_1000_residents=data["per_1000"],
        categories=data["categories"],
        registered_providers_detail=data["detail_count"],
        methodology=METHODOLOGY_TOURISM,
        limitations=data["limitations"],
        unavailable=_unavailable_list(_TOURISM_UNAVAILABLE),
        source=_source(),
    )


async def get_supply(client: DataHubClient, ibge_code: str) -> TourismSupplyResponse:
    data = await _supply_data(client, ibge_code)
    return TourismSupplyResponse(
        ibge_code=ibge_code,
        categories=data["categories"],
        total_providers=data["total"],
        providers_per_1000_residents=data["per_1000"],
        methodology=METHODOLOGY_TOURISM,
        limitations=data["limitations"],
        unavailable=_unavailable_list(
            ["accommodation_capacity", "attractions_inventory", "tour_guides", "tourism_events"]
        ),
        source=_source(),
    )


async def get_demand(client: DataHubClient, ibge_code: str) -> TourismDemandResponse:
    """Demanda: sem fonte no catálogo — observada, digital e fluxo são null.

    A oferta (prestadores cadastrados) NÃO é usada como proxy de demanda:
    contar prestadores não diz quantas pessoas visitaram o município.
    """
    validate_ibge_code(ibge_code)
    return TourismDemandResponse(
        ibge_code=ibge_code,
        status="unavailable",
        methodology=(
            "Demanda turística (spec §9): demanda observada = visitantes contados; "
            "interesse digital = buscas/cliques; fluxo registrado = visitas com "
            "registro. São medidas diferentes e nenhuma tem fonte no catálogo do "
            "Hub — por isso todas são null com as fontes necessárias."
        ),
        limitations=[
            "Nenhuma fonte de demanda no catálogo do Data Hub: sem registros de visitação, pesquisas ou analytics integrados.",
            "A oferta Cadastur (prestadores) não é proxy de demanda e não foi usada como tal.",
            "Interesse digital (buscas/cliques) não é visita realizada e não seria contado como fluxo mesmo com fonte.",
        ],
        unavailable=_unavailable_list(_DEMAND_UNAVAILABLE),
        source=_source(),
    )


async def get_seasonality(client: DataHubClient, ibge_code: str) -> TourismSeasonalityResponse:
    validate_ibge_code(ibge_code)
    payload = await client.get_indicator_history("registered_tourism_providers", territory=ibge_code, limit=1000)
    points = [
        (parse_history_point(raw)["period"], parse_history_point(raw)["value"])
        for raw in extract_list(payload)
    ]
    monthly_periods = {p for p, _ in points if p is not None and len(str(p)) >= 7 and str(p)[4] == "-"}
    limitations = [
        "Sazonalidade exige série mensal: pelo menos 12 observações em meses distintos (um ciclo anual completo).",
    ]
    if len(monthly_periods) < SEASONALITY_MIN_MONTHLY_POINTS:
        limitations.append(
            f"Série com {len(monthly_periods)} mês(es) distinto(s) — abaixo do mínimo de "
            f"{SEASONALITY_MIN_MONTHLY_POINTS}. Séries anuais não permitem falar de sazonalidade."
        )
        return TourismSeasonalityResponse(
            ibge_code=ibge_code,
            status="unavailable",
            methodology=METHODOLOGY_TOURISM,
            limitations=limitations,
            unavailable=_unavailable_list(["visitor_count"]),
            source=_source(),
        )
    meta = get_indicator_meta("registered_tourism_providers")
    analysis = SeriesAnalysis(**analyze_series("registered_tourism_providers", points, unit=meta["unit"] if meta else None))
    numeric = [(p, float(v)) for p, v in points if p is not None and isinstance(v, (int, float))]
    peak = max(numeric, key=lambda pv: pv[1])[0] if numeric else None
    trough = min(numeric, key=lambda pv: pv[1])[0] if numeric else None
    return TourismSeasonalityResponse(
        ibge_code=ibge_code,
        status="available",
        analysis=analysis,
        peak_period=peak,
        trough_period=trough,
        methodology=METHODOLOGY_TOURISM,
        limitations=limitations,
        source=_source(),
    )


async def get_visitor_profile(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(
            ["visitor_profile", "visitor_origin", "average_stay", "visitor_spending", "visitor_satisfaction"]
        ),
        limitations=[
            "Perfil, origem, permanência, gastos e satisfação dos visitantes dependem de pesquisa própria (ex.: via QR Code) — sem fonte integrada.",
            "Sem pesquisa, nenhuma estimativa de perfil é apresentada.",
        ],
        source=_source(),
    )


async def get_accommodation(client: DataHubClient, ibge_code: str) -> TourismAccommodationResponse:
    data = await _supply_data(client, ibge_code)
    latest = data["latest"]
    value = _numeric(latest["registered_accommodation_providers"].value) if "registered_accommodation_providers" in latest else None
    category = next((c for c in data["categories"] if c.indicator == "registered_accommodation_providers"), None)
    return TourismAccommodationResponse(
        ibge_code=ibge_code,
        providers=value,
        per_1000_residents=category.per_1000_residents if category else None,
        share_percent=category.share_percent if category else None,
        reference_period=latest["registered_accommodation_providers"].reference_period
        if "registered_accommodation_providers" in latest
        else None,
        methodology=METHODOLOGY_TOURISM,
        limitations=data["limitations"]
        + ["Capacidade (leitos/quartos) e ocupação hoteleira não existem no catálogo: só o nº de prestadores de hospedagem."],
        unavailable=_unavailable_list(["accommodation_capacity", "hotel_occupancy_rate"]),
        source=_source(),
    )


async def get_opportunities(client: DataHubClient, ibge_code: str) -> TourismOpportunitiesResponse:
    data = await _supply_data(client, ibge_code)
    opportunities: list[Opportunity] = []
    limitations = list(data["limitations"])
    total = data["total"]
    categories = data["categories"]
    if total is not None and total == 0:
        opportunities.append(
            Opportunity(
                id="oferta-formal-ausente",
                category="tourism",
                title="Hipótese: oferta turística formal registrada ausente",
                description=(
                    "Nenhum prestador turístico cadastrado no Cadastur para o município. "
                    "A hipótese é de sub-registro ou de oferta informal — a confirmar com inventário municipal."
                ),
                evidence=["Total de prestadores registrados (Cadastur): 0."],
                indicators=["registered_tourism_providers"],
                priority="medium",
                limitations=["Zero no Cadastur não prova ausência de oferta: pode ser sub-registro."],
            )
        )
    if total is not None and total > 0 and data["per_1000"] is not None and data["per_1000"] < 1.0:
        opportunities.append(
            Opportunity(
                id="densidade-oferta-baixa",
                category="tourism",
                title="Hipótese: baixa densidade de oferta formal por habitante",
                description=(
                    f"Menos de 1 prestador registrado por 1.000 habitantes ({data['per_1000']:.2f}). "
                    "A oferta formal pode estar abaixo do potencial — a confirmar com inventário e demanda."
                ),
                evidence=[f"Prestadores por 1.000 habitantes: {data['per_1000']:.2f} (limiar heurístico: 1,00)."],
                indicators=["registered_tourism_providers", "population_estimate"],
                priority="low",
                limitations=["Limiar de 1,00 é heurístico, não científico; sem dados de demanda, não se sabe se há lacuna real."],
            )
        )
    acc = next((c for c in categories if c.indicator == "registered_accommodation_providers"), None)
    if acc is not None and acc.share_percent is not None and acc.share_percent < 20.0 and total:
        opportunities.append(
            Opportunity(
                id="hospedagem-proporcao-baixa",
                category="tourism",
                title="Hipótese: hospedagem com baixa participação na oferta registrada",
                description=(
                    f"A hospedagem responde por {acc.share_percent:.1f}% dos prestadores registrados. "
                    "Se houver demanda de pernoite, a capacidade de hospedagem pode ser o gargalo — a confirmar com dados de visitação."
                ),
                evidence=[f"Participação da hospedagem na oferta registrada: {acc.share_percent:.1f}%."],
                indicators=["registered_accommodation_providers", "registered_tourism_providers"],
                priority="low",
                limitations=["Participação no Cadastur não mede capacidade (leitos) nem demanda de pernoite."],
            )
        )
    if not opportunities:
        limitations.append("Sem evidências suficientes na oferta registrada para formular hipóteses de oportunidade.")
    return TourismOpportunitiesResponse(
        ibge_code=ibge_code, opportunities=opportunities, limitations=limitations, source=_source()
    )


async def get_sustainability(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(["tourism_sustainability", "attractions_inventory"]),
        limitations=[
            "Sustentabilidade turística não tem indicador no catálogo do Data Hub.",
            "Depende do Ribeira Sustain e de inventários municipais (áreas protegidas, saneamento, resíduos).",
            "Nenhum diagnóstico ambiental conclusivo é produzido sem dados e metodologia compatíveis.",
        ],
        source=_source(),
    )
