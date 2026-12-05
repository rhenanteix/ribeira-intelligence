"""Serviço territorial — perfil municipal consolidado a partir do Data Hub.

Só usa dados que o Hub devolver. Sem dados, o perfil informa a indisponibilidade
e a cobertura — nunca inventa população, PIB ou qualquer indicador.
"""

from __future__ import annotations

from datetime import datetime, timezone

from ...clients.data_hub.client import DataHubClient
from ...core.exceptions import IntelligenceError
from ...domain.entities import validate_ibge_code
from ...domain.indicators import UNAVAILABLE_INDICATORS
from ...schemas import (
    HistoryResponse,
    IndicatorListResponse,
    IndicatorValue,
    MunicipalityListResponse,
    MunicipalityProfile,
    MunicipalitySummary,
    RegionOverviewResponse,
    SeriesAnalysis,
    SourceInfo,
    TerritorialDiagnosis,
    UnavailableIndicator,
)
from ..analytics import analyze_series
from ..benchmarking.service import METHODOLOGY_BENCHMARK, compare
from ..economic.service import get_overview as get_economic_overview
from ..normalize import (
    extract_dict,
    extract_list,
    parse_history_point,
    parse_indicator,
    parse_municipality,
)
from .regions import get_region, region_codes


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _source() -> SourceInfo:
    return SourceInfo(source="ribeira-data-hub", retrieved_at=_now())


async def list_municipalities(
    client: DataHubClient, uf: str | None = None, name: str | None = None
) -> MunicipalityListResponse:
    payload = await client.list_municipalities(uf=uf, name=name)
    items = [MunicipalitySummary(**parse_municipality(raw)) for raw in extract_list(payload)]
    return MunicipalityListResponse(items=items, count=len(items), source=_source())


async def get_profile(client: DataHubClient, ibge_code: str) -> MunicipalityProfile:
    validate_ibge_code(ibge_code)
    raw_municipality = extract_dict(await client.get_municipality(ibge_code))
    parsed = parse_municipality(raw_municipality)
    indicators = await _fetch_indicators(client, ibge_code)
    available = sum(1 for ind in indicators if ind.status == "available")
    return MunicipalityProfile(
        ibge_code=ibge_code,
        name=parsed["name"],
        uf=parsed["uf"],
        attributes=parsed["attributes"],
        indicators=indicators,
        indicators_available=available,
        indicators_unavailable=len(indicators) - available,
        source=_source(),
    )


async def get_indicators(
    client: DataHubClient, ibge_code: str, indicator: str | None = None, period: str | None = None
) -> IndicatorListResponse:
    validate_ibge_code(ibge_code)
    indicators = await _fetch_indicators(client, ibge_code, indicator=indicator, period=period)
    return IndicatorListResponse(
        municipality_code=ibge_code, indicators=indicators, count=len(indicators), source=_source()
    )


async def get_history(
    client: DataHubClient, ibge_code: str, indicator: str, limit: int = 100
) -> HistoryResponse:
    validate_ibge_code(ibge_code)
    payload = await client.get_indicator_history(indicator, territory=ibge_code, limit=limit)
    points = [parse_history_point(raw) for raw in extract_list(payload)]
    # Observações sem valor não contam como dado disponível, mas são mantidas
    # na série para transparência (o frontend decide como exibir).
    return HistoryResponse(
        municipality_code=ibge_code,
        indicator=indicator,
        points=points,
        count=len(points),
        status="available" if points else "empty",
        source=_source(),
    )


async def _fetch_indicators(
    client: DataHubClient, ibge_code: str, indicator: str | None = None, period: str | None = None
) -> list[IndicatorValue]:
    payload = await client.get_municipality_indicators(ibge_code, indicator=indicator, period=period)
    return [
        IndicatorValue(**parse_indicator(raw, ibge_code)) for raw in extract_list(payload)
    ]


def _gaps() -> list[UnavailableIndicator]:
    """Lacunas de informação: indicadores previstos no spec, ausentes no catálogo."""
    return [
        UnavailableIndicator(
            code=str(item["code"]),
            name=str(item.get("name")),
            reason=str(item.get("reason")),
            required_sources=[str(s) for s in item.get("required_sources", [])],
            note=str(item.get("note")) if item.get("note") else None,
        )
        for item in UNAVAILABLE_INDICATORS
    ]


async def get_diagnosis(client: DataHubClient, ibge_code: str) -> TerritorialDiagnosis:
    """Diagnóstico municipal: evolução populacional e do PIB, densidade e lacunas.

    Distribuição etária, renda, infraestrutura e serviços públicos NÃO entram:
    não há indicador real para eles no catálogo — estão listados em ``gaps``.
    """
    validate_ibge_code(ibge_code)
    profile = await get_profile(client, ibge_code)
    by_code = {ind.indicator: ind for ind in profile.indicators}
    limitations: list[str] = []
    pop_analysis: SeriesAnalysis | None = None
    gdp_analysis: SeriesAnalysis | None = None
    for code, attr in (
        ("population_estimate", "population_evolution"),
        ("municipality_gdp", "gdp_evolution"),
    ):
        payload = await client.get_indicator_history(code, territory=ibge_code, limit=1000)
        points = [
            (parse_history_point(raw)["period"], parse_history_point(raw)["value"])
            for raw in extract_list(payload)
        ]
        meta_unit = by_code[code].unit if code in by_code else None
        analysis = SeriesAnalysis(**analyze_series(code, points, unit=meta_unit))
        if attr == "population_evolution":
            pop_analysis = analysis
        else:
            gdp_analysis = analysis
        if analysis.observations < 2:
            limitations.append(f"Série de '{code}' insuficiente para análise de evolução.")
    density = None
    pop = by_code.get("population_estimate")
    area = by_code.get("census_territorial_area")
    if pop is not None and area is not None and isinstance(pop.value, (int, float)) and isinstance(area.value, (int, float)) and area.value:
        density = round(float(pop.value) / float(area.value), 2)
    elif "population_density" in by_code and isinstance(by_code["population_density"].value, (int, float)):
        density = float(by_code["population_density"].value)
    economy = await get_economic_overview(client, ibge_code)
    limitations.append(
        "Distribuição etária, renda, infraestrutura e serviços públicos não têm indicador no catálogo do Hub — ver 'gaps'."
    )
    return TerritorialDiagnosis(
        ibge_code=ibge_code,
        name=profile.name,
        uf=profile.uf,
        population_evolution=pop_analysis,
        gdp_evolution=gdp_analysis,
        density=density,
        economy_snapshot=economy,
        gaps=_gaps(),
        limitations=limitations,
        source=_source(),
    )


async def get_region_overview(client: DataHubClient, region_id: str) -> RegionOverviewResponse:
    """Panorama de uma região (lista explícita de IBGEs) via Benchmark Engine."""
    region = get_region(region_id)
    if region is None:
        raise IntelligenceError(
            f"Região desconhecida: {region_id!r}. Regiões disponíveis: vale-do-ribeira.",
            code="region_not_found",
            status_code=404,
        )
    codes = region_codes(region_id)
    indicators = ["population_estimate", "municipality_gdp", "municipality_gdp_per_capita"]
    result = await compare(client, municipalities=codes, indicators=indicators)
    with_data = 0
    for item in result.indicators:
        with_data = max(with_data, sum(1 for v in item.values.values() if v is not None))
    return RegionOverviewResponse(
        region_id=region_id,
        name=region["name"],
        municipalities=codes,
        municipalities_with_data=with_data,
        indicators=result.indicators,
        methodology=METHODOLOGY_BENCHMARK + " Região definida por lista explícita de códigos IBGE.",
        limitations=[
            "Panorama agregado a partir das séries históricas do Hub; municípios sem dado no período comum ficam de fora do ranking.",
            "Valores monetários nominais, sem deflação.",
        ],
        source=_source(),
    )
