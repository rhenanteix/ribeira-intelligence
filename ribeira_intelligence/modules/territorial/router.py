"""Rotas de inteligência territorial (Fase 1).

Tudo aqui é leitura a partir do Data Hub. Dado ausente => status unavailable,
nunca valor inventado.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...schemas import (
    HistoryResponse,
    IndicatorListResponse,
    MunicipalityListResponse,
    MunicipalityProfile,
    RegionOverviewResponse,
    TerritorialDiagnosis,
)
from . import service

router = APIRouter(prefix="/territorial", tags=["territorial"])


@router.get("/regions/{region_id}/overview", response_model=RegionOverviewResponse)
async def get_region_overview(
    region_id: str = Path(..., description="Região, ex.: vale-do-ribeira"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> RegionOverviewResponse:
    return await service.get_region_overview(client, region_id)


@router.get("/{ibge_code}/diagnosis", response_model=TerritorialDiagnosis)
async def get_diagnosis(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> TerritorialDiagnosis:
    return await service.get_diagnosis(client, ibge_code)


@router.get("/municipalities", response_model=MunicipalityListResponse)
async def list_municipalities(
    uf: str | None = Query(default=None, description="UF, ex.: SP"),
    name: str | None = Query(default=None, description="Filtro por nome"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> MunicipalityListResponse:
    return await service.list_municipalities(client, uf=uf, name=name)


@router.get("/{ibge_code}/profile", response_model=MunicipalityProfile)
async def get_profile(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos, ex.: 3542602 (Registro/SP)"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> MunicipalityProfile:
    return await service.get_profile(client, ibge_code)


@router.get("/{ibge_code}/indicators", response_model=IndicatorListResponse)
async def get_indicators(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    indicator: str | None = Query(default=None),
    period: str | None = Query(default=None),
    client: DataHubClient = Depends(get_data_hub_client),
) -> IndicatorListResponse:
    return await service.get_indicators(client, ibge_code, indicator=indicator, period=period)


@router.get("/{ibge_code}/history", response_model=HistoryResponse)
async def get_history(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    indicator: str = Query(..., description="Código do indicador, ex.: population"),
    limit: int = Query(default=100, ge=1, le=1000),
    client: DataHubClient = Depends(get_data_hub_client),
) -> HistoryResponse:
    return await service.get_history(client, ibge_code, indicator, limit=limit)
