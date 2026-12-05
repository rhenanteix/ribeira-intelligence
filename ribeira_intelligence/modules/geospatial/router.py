"""Rotas de Geo Intelligence (Fase 6).

Sem renderização de mapas no backend: os endpoints devolvem GeoJSON/JSON
estruturado (EPSG:4326) para consumo pelo frontend da Ribeira Connect.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...schemas import (
    BoundariesResponse,
    GeoCoverageResponse,
    GeoDensityResponse,
    GeoServicesResponse,
    HeatmapResponse,
    PointsOfInterestResponse,
)
from . import service

router = APIRouter(prefix="/geo", tags=["geospatial"])


@router.get("/{ibge_code}/boundaries", response_model=BoundariesResponse)
async def boundaries(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    simplified: bool = Query(default=False, description="Usar a geometria simplificada do Hub, se disponível"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> BoundariesResponse:
    return await service.get_boundaries(client, ibge_code, simplified=simplified)


@router.get("/{ibge_code}/points-of-interest", response_model=PointsOfInterestResponse)
async def points_of_interest(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> PointsOfInterestResponse:
    return await service.get_points_of_interest(client, ibge_code)


@router.get("/{ibge_code}/density", response_model=GeoDensityResponse)
async def density(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> GeoDensityResponse:
    return await service.get_density(client, ibge_code)


@router.get("/{ibge_code}/services", response_model=GeoServicesResponse)
async def services(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> GeoServicesResponse:
    return await service.get_services(client, ibge_code)


@router.get("/{ibge_code}/heatmap", response_model=HeatmapResponse)
async def heatmap(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    weight: str = Query(
        default="providers_per_1000",
        description="Métrica do peso: providers_per_1000 | population_density",
    ),
    client: DataHubClient = Depends(get_data_hub_client),
) -> HeatmapResponse:
    return await service.get_heatmap(client, ibge_code, weight=weight)


@router.get("/{ibge_code}/coverage", response_model=GeoCoverageResponse)
async def coverage(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> GeoCoverageResponse:
    return await service.get_coverage(client, ibge_code)
