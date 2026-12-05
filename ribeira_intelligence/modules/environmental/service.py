"""Environmental Intelligence — inteligência ambiental e territorial sustentável (Fase 5).

Auditoria (ver docs/ENVIRONMENTAL_INTELLIGENCE.md): ZERO indicadores
ambientais no catálogo do Hub (19 datasets: demográficos, econômicos,
Cadastur e geometrias). O conector INMET existe no código do Hub
(``inmet_weather``, estações e histórico diário/horário, tabela
domain.weather_inmet), mas NÃO está no catálogo DATASETS nem é exposto por
nenhum endpoint da API — não há contrato consumível para clima. Não há
cobertura vegetal, uso do solo, áreas protegidas, recursos hídricos,
saneamento ou resíduos em lugar nenhum do catálogo.

O que EXISTE de verdade e é usado aqui: o router geospatial do Hub
(verificado na Fase 5) — geometria municipal (área, centróide, bbox),
vizinhos e indicadores espaciais (gold.spatial_indicators). Isso é contexto
territorial real, NÃO diagnóstico ambiental: área e vizinhança não dizem
nada sobre cobertura vegetal, água ou saneamento.

Regra do spec §12, aplicada aqui: sem dados e metodologia compatíveis, NÃO
se produz diagnóstico ambiental conclusivo. Cada seção sem indicador retorna
disponibilidade, indicadores ausentes e fontes necessárias.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ...clients.data_hub.client import DataHubClient
from ...core.exceptions import DataHubError
from ...domain.entities import validate_ibge_code
from ...domain.indicators import (
    ENVIRONMENTAL_UNAVAILABLE_CODES,
    UNAVAILABLE_INDICATORS,
)
from ...schemas import (
    EnvironmentalOverviewResponse,
    SourceInfo,
    SpatialIndicatorValue,
    UnavailableIndicator,
    UnavailableSectionResponse,
)
from ..normalize import extract_list

METHODOLOGY_ENVIRONMENTAL = (
    "Inteligência ambiental a partir do Ribeira Data Hub. Auditoria da Fase 5: "
    "nenhum indicador ambiental no catálogo do Hub (19 datasets verificados) — "
    "por isso cobertura vegetal, uso do solo, áreas protegidas, recursos "
    "hídricos, saneamento, resíduos e clima são retornados como indisponíveis, "
    "com as fontes necessárias. O overview traz contexto territorial real do "
    "router geospatial do Hub (geometria, área, centróide, bbox, vizinhos e "
    "indicadores espaciais), que NÃO é diagnóstico ambiental: sem indicadores, "
    "nenhuma conclusão sobre o estado do meio ambiente é apresentada."
)

PRIORITY_SOURCES_ENVIRONMENTAL = [
    "MapBiomas (cobertura vegetal e uso do solo)",
    "SNUC / ICMBio (áreas protegidas)",
    "ANA (recursos hídricos)",
    "SNIS (saneamento e resíduos)",
    "INMET (clima — conector existe no Hub, sem publicação no catálogo/API)",
    "Ribeira Sustain (sustentabilidade territorial)",
]

_ENVIRONMENTAL_LIMITATIONS = [
    "Nenhum indicador ambiental no catálogo do Data Hub: cobertura vegetal, uso do solo, áreas protegidas, água, saneamento, resíduos e clima indisponíveis.",
    "O conector INMET existe no código do Hub, mas sem publicação no catálogo/API não há contrato consumível para clima.",
    "Geometria, área e vizinhos são contexto territorial — não sustentam diagnóstico ambiental.",
    "Nenhum diagnóstico ambiental conclusivo é produzido sem dados e metodologia compatíveis.",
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


async def _geometry(client: DataHubClient, ibge_code: str) -> dict[str, Any] | None:
    """Geometria do Hub; None quando o endpoint não responde (404 etc.)."""
    try:
        payload = await client.get_municipality_geometry(ibge_code)
    except DataHubError:
        return None
    return payload if isinstance(payload, dict) else None


async def _neighbors(client: DataHubClient, ibge_code: str) -> list[dict[str, Any]]:
    try:
        payload = await client.get_municipality_neighbors(ibge_code)
    except DataHubError:
        return []
    return [item for item in extract_list(payload) if isinstance(item, dict)]


async def _spatial_indicators(client: DataHubClient, ibge_code: str) -> list[SpatialIndicatorValue]:
    try:
        payload = await client.get_spatial_indicators(ibge_code)
    except DataHubError:
        return []
    out: list[SpatialIndicatorValue] = []
    for raw in extract_list(payload):
        if isinstance(raw, dict) and raw.get("indicator_code"):
            out.append(
                SpatialIndicatorValue(
                    indicator_code=str(raw["indicator_code"]),
                    reference_period=str(raw["reference_period"]) if raw.get("reference_period") else None,
                    value=float(raw["value"]) if isinstance(raw.get("value"), (int, float)) else None,
                    unit=str(raw["unit"]) if raw.get("unit") else None,
                    methodology=str(raw["methodology"]) if raw.get("methodology") else None,
                )
            )
    return out


async def get_overview(client: DataHubClient, ibge_code: str) -> EnvironmentalOverviewResponse:
    validate_ibge_code(ibge_code)
    geometry = await _geometry(client, ibge_code)
    neighbors = await _neighbors(client, ibge_code)
    spatial = await _spatial_indicators(client, ibge_code)
    limitations = list(_ENVIRONMENTAL_LIMITATIONS)
    area = None
    if geometry is not None:
        raw_area = geometry.get("area_km2")
        area = float(raw_area) if isinstance(raw_area, (int, float)) else None
    if geometry is None:
        limitations.append("Geometria municipal (/geo/municipalities/{code}/geometry) não respondeu: área, centróide e bbox indisponíveis.")
    if not spatial:
        limitations.append("Sem indicadores espaciais (gold.spatial_indicators) para o município.")
    return EnvironmentalOverviewResponse(
        ibge_code=ibge_code,
        status="partial",
        area_km2=area,
        centroid=geometry.get("centroid") if geometry else None,
        bbox=geometry.get("bbox") if geometry else None,
        neighbors=neighbors,
        spatial_indicators=spatial,
        methodology=METHODOLOGY_ENVIRONMENTAL,
        limitations=limitations,
        unavailable=_unavailable_list(ENVIRONMENTAL_UNAVAILABLE_CODES),
        priority_sources=list(PRIORITY_SOURCES_ENVIRONMENTAL),
        source=_source(),
    )


async def get_land_use(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(["vegetation_cover", "land_use"]),
        limitations=list(_ENVIRONMENTAL_LIMITATIONS)
        + ["Sem MapBiomas, não há como distinguir cobertura vegetal de uso do solo — a área total (geometria) não é uso do solo."],
        source=_source(),
    )


async def get_protected_areas(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(["protected_areas"]),
        limitations=list(_ENVIRONMENTAL_LIMITATIONS)
        + ["Sem SNUC/ICMBio, não há como afirmar que parcela do território está em unidade de conservação."],
        source=_source(),
    )


async def get_water(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(["water_resources", "sanitation_coverage"]),
        limitations=list(_ENVIRONMENTAL_LIMITATIONS)
        + ["Sem ANA/SNIS, não há dado de recursos hídricos nem de cobertura de água e esgoto."],
        source=_source(),
    )


async def get_sustainability(client: DataHubClient, ibge_code: str) -> UnavailableSectionResponse:
    validate_ibge_code(ibge_code)
    return UnavailableSectionResponse(
        ibge_code=ibge_code,
        unavailable=_unavailable_list(["territorial_sustainability", "solid_waste", "climate_indicators"]),
        limitations=list(_ENVIRONMENTAL_LIMITATIONS)
        + [
            "Sustentabilidade territorial depende do Ribeira Sustain e das fontes ambientais acima.",
            "Nenhum índice de sustentabilidade é calculado sem os indicadores que o compõem.",
        ],
        source=_source(),
    )
