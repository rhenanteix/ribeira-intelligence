"""Geo Intelligence — inteligência geoespacial (Fase 6).

Usa o router geospatial VERIFICADO do Hub (``/api/v1/geo/...``): geometria
municipal (``ST_AsGeoJSON``), vizinhos e indicadores espaciais. Sem PostGIS
próprio nesta fase — não há banco geoespacial validado aqui; a modelagem
futura está em ``docs/GEOSPATIAL.md``. O backend NÃO renderiza mapas:
retorna JSON/GeoJSON estruturado para o frontend da Ribeira Connect.

CRS: o Hub não declara o CRS explicitamente no router; as coordenadas vêm
de ``ST_AsGeoJSON`` em ordem longitude/latitude, padrão da malha do IBGE —
o Intelligence as trata como EPSG:4326 e VALIDA os intervalos (lon −180..180,
lat −90..90). Coordenada fora do intervalo é descartada como inválida,
nunca plotada.

Pontos de interesse: ``silver.tourism_providers`` do Hub NÃO tem colunas de
latitude/longitude (verificado na migração 0002 do Hub: só provider_key,
name, category, municipality_code, status, reference_date, run_id). Por
isso nenhum prestador é georreferenciável hoje: o endpoint retorna os
prestadores sem coordenadas + contagem, com status ``unavailable`` para a
geolocalização — nunca ponto inventado. Se o Hub passar a expor coordenadas
(``latitude``/``longitude`` ou geometria), o parser as usa.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ...clients.data_hub.client import DataHubClient
from ...core.exceptions import DataHubError, IntelligenceError
from ...domain.entities import validate_ibge_code
from ...schemas import (
    BoundariesResponse,
    GeoCoverageResponse,
    GeoDensityResponse,
    GeoFeature,
    GeoFeatureCollection,
    GeoServicesResponse,
    HeatmapPoint,
    HeatmapResponse,
    PointOfInterest,
    PointsOfInterestResponse,
    ProviderCategory,
    SourceInfo,
    UnavailableIndicator,
)
from ..normalize import extract_list, parse_indicator
from ..territorial.regions import REGIONS, region_codes
from ..tourism import service as tourism_service

CRS = "EPSG:4326"

METHODOLOGY_GEO = (
    "Inteligência geoespacial a partir do router /geo do Ribeira Data Hub "
    "(geometria municipal via ST_AsGeoJSON, vizinhos e indicadores espaciais). "
    "Coordenadas tratadas como EPSG:4326 (longitude/latitude) e validadas por "
    "intervalo. Sem PostGIS próprio nesta fase; sem renderização de mapas — "
    "o backend devolve GeoJSON/JSON estruturado. Prestadores Cadastur não "
    "têm coordenadas no Hub e, por isso, não são georreferenciados."
)

_HEATMAP_WEIGHTS = {
    "providers_per_1000": "Prestadores turísticos por 1.000 habitantes (Cadastur)",
    "population_density": "Densidade demográfica (hab./km², IBGE)",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _source() -> SourceInfo:
    return SourceInfo(source="ribeira-data-hub", retrieved_at=_now())


def _numeric(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def _is_valid_lon_lat(lon: float, lat: float) -> bool:
    return -180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0


def _walk_coordinates(coords: Any) -> list[tuple[float, float]]:
    """Percorre coordenadas GeoJSON recursivamente e valida os intervalos."""
    points: list[tuple[float, float]] = []
    if isinstance(coords, (list, tuple)):
        if (
            len(coords) >= 2
            and isinstance(coords[0], (int, float))
            and isinstance(coords[1], (int, float))
        ):
            lon, lat = float(coords[0]), float(coords[1])
            if not _is_valid_lon_lat(lon, lat):
                raise IntelligenceError(
                    f"Coordenada fora do intervalo válido (lon={lon}, lat={lat}).",
                    code="invalid_geometry",
                    status_code=502,
                )
            points.append((lon, lat))
        else:
            for item in coords:
                points.extend(_walk_coordinates(item))
    return points


def validate_geometry(geometry: Any) -> bool:
    """Uma geometria GeoJSON é válida se for Polygon/MultiPolygon com coordenadas em intervalo."""
    if not isinstance(geometry, dict):
        return False
    if geometry.get("type") not in ("Polygon", "MultiPolygon"):
        return False
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or not coords:
        return False
    try:
        return len(_walk_coordinates(coords)) > 0
    except IntelligenceError:
        return False


def _feature_collection(features: list[GeoFeature]) -> GeoFeatureCollection:
    return GeoFeatureCollection(type="FeatureCollection", features=features, crs=CRS)


def _geometry_or_none(client_payload: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(client_payload, dict):
        return None
    geometry = client_payload.get("geometry")
    return geometry if isinstance(geometry, dict) else None


async def _geometry(client: DataHubClient, ibge_code: str) -> dict[str, Any] | None:
    try:
        return await client.get_municipality_geometry(ibge_code)
    except DataHubError:
        return None


def _extract_coordinates(provider: dict[str, Any]) -> tuple[float, float] | None:
    """Coordenadas de um prestador, se o Hub um dia expuser (hoje não expõe)."""
    lat = _numeric(provider.get("latitude") or provider.get("lat"))
    lon = _numeric(provider.get("longitude") or provider.get("lon") or provider.get("lng"))
    if lat is not None and lon is not None and _is_valid_lon_lat(lon, lat):
        return lon, lat
    geometry = provider.get("geometry")
    if isinstance(geometry, dict) and geometry.get("type") == "Point":
        coords = geometry.get("coordinates")
        if isinstance(coords, list) and len(coords) >= 2:
            lon, lat = _numeric(coords[0]), _numeric(coords[1])
            if lon is not None and lat is not None and _is_valid_lon_lat(lon, lat):
                return lon, lat
    return None


async def get_boundaries(
    client: DataHubClient, ibge_code: str, simplified: bool = False
) -> BoundariesResponse:
    validate_ibge_code(ibge_code)
    try:
        payload = await client.get_municipality_geometry(ibge_code, simplified=simplified)
    except DataHubError:
        payload = None
    geometry = _geometry_or_none(payload)
    if simplified and payload is not None and payload.get("geometry_simplified"):
        geometry = payload["geometry_simplified"]
    if geometry is None:
        raise IntelligenceError(
            f"Geometria do município {ibge_code} indisponível no Data Hub.",
            code="geometry_unavailable",
            status_code=502,
        )
    if not validate_geometry(geometry):
        raise IntelligenceError(
            f"Geometria do município {ibge_code} inválida (tipo ou coordenadas fora do intervalo).",
            code="invalid_geometry",
            status_code=502,
        )
    feature = GeoFeature(
        type="Feature",
        geometry=geometry,
        properties={
            "territory_code": payload.get("territory_code", ibge_code),
            "territory_name": payload.get("territory_name"),
            "uf": payload.get("uf"),
            "area_km2": payload.get("area_km2"),
        },
    )
    return BoundariesResponse(
        ibge_code=ibge_code,
        name=payload.get("territory_name"),
        uf=payload.get("uf"),
        area_km2=_numeric(payload.get("area_km2")),
        crs=CRS,
        geojson=_feature_collection([feature]),
        methodology=METHODOLOGY_GEO,
        limitations=[
            "CRS tratado como EPSG:4326: o router do Hub não declara o CRS explicitamente; as coordenadas vêm de ST_AsGeoJSON em longitude/latitude.",
            "Geometria simplificada só é usada quando ?simplified=true e o Hub a devolve.",
        ],
        source=_source(),
    )


async def get_points_of_interest(client: DataHubClient, ibge_code: str) -> PointsOfInterestResponse:
    validate_ibge_code(ibge_code)
    try:
        payload = await client.get_tourism_summary(ibge_code)
    except DataHubError:
        payload = None
    providers: list[dict[str, Any]] = []
    if isinstance(payload, dict) and isinstance(payload.get("providers"), list):
        providers = [p for p in payload["providers"] if isinstance(p, dict)]
    points: list[PointOfInterest] = []
    features: list[GeoFeature] = []
    for provider in providers:
        coords = _extract_coordinates(provider)
        name = provider.get("name")
        point = PointOfInterest(
            name=str(name) if name is not None else None,
            category=str(provider["category"]) if provider.get("category") else None,
            municipality_code=ibge_code,
            latitude=coords[1] if coords else None,
            longitude=coords[0] if coords else None,
            has_coordinates=coords is not None,
        )
        points.append(point)
        if coords:
            features.append(
                GeoFeature(
                    type="Feature",
                    geometry={"type": "Point", "coordinates": [coords[0], coords[1]]},
                    properties={"name": point.name, "category": point.category},
                )
            )
    georeferenced = sum(1 for p in points if p.has_coordinates)
    limitations = [
        "silver.tourism_providers não tem latitude/longitude no Hub (verificado na migração 0002): nenhum prestador é georreferenciável hoje.",
        "Pontos só aparecem no GeoJSON quando o Hub expuser coordenadas; sem elas, a lista traz nome e categoria, sem geometria inventada.",
    ]
    return PointsOfInterestResponse(
        ibge_code=ibge_code,
        status="available" if points else "unavailable",
        points=points,
        georeferenced_count=georeferenced,
        providers_without_coordinates=len(points) - georeferenced,
        geojson=_feature_collection(features),
        methodology=METHODOLOGY_GEO,
        limitations=limitations,
        unavailable=[
            UnavailableIndicator(
                code="poi_coordinates",
                name="Coordenadas dos prestadores turísticos",
                reason="not_in_data_hub_catalog",
                required_sources=["Cadastur (detalhado, com coordenadas)", "Inventários municipais"],
                note="A tabela silver.tourism_providers não tem colunas de coordenadas.",
            )
        ],
        source=_source(),
    )


async def get_density(client: DataHubClient, ibge_code: str) -> GeoDensityResponse:
    validate_ibge_code(ibge_code)
    geometry = await _geometry(client, ibge_code)
    area = _numeric(geometry.get("area_km2")) if geometry else None
    latest: dict[str, dict[str, Any]] = {}
    try:
        payload = await client.get_municipality_indicators(ibge_code)
        for raw in extract_list(payload):
            parsed = parse_indicator(raw, ibge_code)
            current = latest.get(parsed["indicator"])
            if current is None or (parsed["reference_period"] or "") >= (current["reference_period"] or ""):
                latest[parsed["indicator"]] = {
                    "value": parsed["value"],
                    "reference_period": parsed["reference_period"],
                }
    except DataHubError:
        latest = {}
    population = _numeric(latest.get("population_estimate", {}).get("value"))
    density_indicator = _numeric(latest.get("population_density", {}).get("value"))
    providers = _numeric(latest.get("registered_tourism_providers", {}).get("value"))
    computed = round(population / area, 2) if population is not None and area else None
    limitations = [
        "Densidade calculada = população estimada / área da geometria; o indicador population_density do Hub (censo) é reportado separadamente e pode divergir (períodos e fontes diferentes).",
    ]
    if area is None:
        limitations.append("Área indisponível (geometria sem resposta): densidade calculada e prestadores por km² indisponíveis.")
    if population is None:
        limitations.append("População estimada indisponível: densidade calculada indisponível.")
    return GeoDensityResponse(
        ibge_code=ibge_code,
        area_km2=area,
        population=population,
        density_per_km2=computed,
        population_density_indicator=density_indicator,
        population_density_reference_period=latest.get("population_density", {}).get("reference_period"),
        providers_per_km2=round(providers / area, 4) if providers is not None and area else None,
        methodology=METHODOLOGY_GEO,
        limitations=limitations,
        source=_source(),
    )


async def get_services(client: DataHubClient, ibge_code: str) -> GeoServicesResponse:
    validate_ibge_code(ibge_code)
    supply = await tourism_service.get_supply(client, ibge_code)
    geometry = await _geometry(client, ibge_code)
    area = _numeric(geometry.get("area_km2")) if geometry else None
    categories = [
        ProviderCategory(
            indicator=c.indicator,
            category=c.category,
            value=c.value,
            share_percent=c.share_percent,
            per_1000_residents=c.per_1000_residents,
            per_km2=round(c.value / area, 4) if c.value is not None and area else None,
            reference_period=c.reference_period,
            status=c.status,
        )
        for c in supply.categories
    ]
    limitations = list(supply.limitations)
    if area is None:
        limitations.append("Área indisponível (geometria sem resposta): prestadores por km² indisponíveis.")
    return GeoServicesResponse(
        ibge_code=ibge_code,
        area_km2=area,
        total_providers=supply.total_providers,
        categories=categories,
        methodology=METHODOLOGY_GEO,
        limitations=limitations,
        unavailable=list(supply.unavailable),
        source=_source(),
    )


async def get_heatmap(
    client: DataHubClient, ibge_code: str, weight: str = "providers_per_1000"
) -> HeatmapResponse:
    validate_ibge_code(ibge_code)
    if weight not in _HEATMAP_WEIGHTS:
        raise IntelligenceError(
            f"Peso inválido: {weight!r}. Esperado: {sorted(_HEATMAP_WEIGHTS)}.",
            code="invalid_weight",
            status_code=422,
        )
    # Fetches paralelos (semáforo de 8): sequencial, um Hub fora faria cada
    # município esgotar os retries antes do circuit-breaker abrir.
    import asyncio

    semaphore = asyncio.Semaphore(8)

    async def _one(code: str) -> HeatmapPoint | str:
        async with semaphore:
            return await _heatmap_point(client, code, weight)

    results = await asyncio.gather(*[_one(code) for code in region_codes("vale-do-ribeira")])
    points = [r for r in results if isinstance(r, HeatmapPoint)]
    without_data = [r for r in results if isinstance(r, str)]
    limitations = [
        "Dados PREPARADOS para mapa de calor — o backend não renderiza mapas: cada ponto é o centróide do município com um peso (a renderização é do frontend).",
        "Municípios sem centróide ou sem o indicador do peso ficam fora do mapa e são listados em municipalities_without_data.",
    ]
    return HeatmapResponse(
        ibge_code=ibge_code,
        weight_metric=weight,
        weight_description=_HEATMAP_WEIGHTS[weight],
        points=points,
        municipalities_with_data=len(points),
        municipalities_without_data=without_data,
        methodology=METHODOLOGY_GEO,
        limitations=limitations,
        source=_source(),
    )


async def _heatmap_point(
    client: DataHubClient, code: str, weight: str
) -> HeatmapPoint | str:
    """Um ponto do heatmap, ou o código do município quando sem dados."""
    geometry = await _geometry(client, code)
    centroid = geometry.get("centroid") if geometry else None
    coords = None
    if isinstance(centroid, dict) and centroid.get("type") == "Point":
        raw = centroid.get("coordinates")
        if isinstance(raw, list) and len(raw) >= 2:
            lon, lat = _numeric(raw[0]), _numeric(raw[1])
            if lon is not None and lat is not None and _is_valid_lon_lat(lon, lat):
                coords = {"longitude": lon, "latitude": lat}
    if coords is None:
        return code
    weight_value: float | None = None
    period: str | None = None
    try:
        payload = await client.get_municipality_indicators(code)
        latest: dict[str, dict[str, Any]] = {}
        for raw_item in extract_list(payload):
            parsed = parse_indicator(raw_item, code)
            current = latest.get(parsed["indicator"])
            if current is None or (parsed["reference_period"] or "") >= (current["reference_period"] or ""):
                latest[parsed["indicator"]] = {
                    "value": parsed["value"],
                    "reference_period": parsed["reference_period"],
                }
        if weight == "providers_per_1000":
            providers = _numeric(latest.get("registered_tourism_providers", {}).get("value"))
            population = _numeric(latest.get("population_estimate", {}).get("value"))
            if providers is not None and population:
                weight_value = round(providers / population * 1000.0, 4)
                period = latest.get("registered_tourism_providers", {}).get("reference_period")
        else:
            weight_value = _numeric(latest.get("population_density", {}).get("value"))
            period = latest.get("population_density", {}).get("reference_period")
    except DataHubError:
        weight_value = None
    if weight_value is None:
        return code
    name = geometry.get("territory_name") if geometry else None
    return HeatmapPoint(
        ibge_code=code,
        name=name,
        centroid=coords,
        weight=weight_value,
        weight_metric=weight,
        reference_period=period,
    )


async def get_coverage(client: DataHubClient, ibge_code: str) -> GeoCoverageResponse:
    validate_ibge_code(ibge_code)
    region = REGIONS["vale-do-ribeira"]
    import asyncio

    semaphore = asyncio.Semaphore(8)

    async def _one(code: str) -> dict[str, Any]:
        async with semaphore:
            geometry = await _geometry(client, code)
            has = geometry is not None and _geometry_or_none(geometry) is not None
            return {
                "ibge_code": code,
                "name": next(
                    (m["name"] for m in region["municipalities"] if m["code"] == code), None
                ),
                "has_geometry": has,
                "area_km2": _numeric(geometry.get("area_km2")) if geometry else None,
            }

    entries = await asyncio.gather(*[_one(code) for code in region_codes("vale-do-ribeira")])
    with_geometry = sum(1 for e in entries if e["has_geometry"])
    total = len(entries)
    return GeoCoverageResponse(
        ibge_code=ibge_code,
        region_id="vale-do-ribeira",
        region_name=region["name"],
        municipalities_total=total,
        municipalities_with_geometry=with_geometry,
        coverage=round(with_geometry / total, 4) if total else None,
        entries=entries,
        methodology=METHODOLOGY_GEO,
        limitations=[
            "Cobertura = municípios da região com geometria carregada no Hub (silver.municipality_geometries).",
            "Sem geometria, o município fica fora de boundaries, density (área) e heatmap (centróide).",
        ],
        source=_source(),
    )
