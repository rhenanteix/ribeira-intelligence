"""Rotas de inteligência econômica (Fase 2).

Só indicadores reais do catálogo do Hub. Emprego e empresas retornam
``unavailable`` com as fontes necessárias — nunca valores inventados.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...schemas import (
    EconomicOpportunitiesResponse,
    EconomicOverviewResponse,
    EconomicTrendsResponse,
    UnavailableSectionResponse,
)
from . import service

router = APIRouter(prefix="/economic", tags=["economic"])


@router.get("/{ibge_code}/overview", response_model=EconomicOverviewResponse)
async def overview(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> EconomicOverviewResponse:
    return await service.get_overview(client, ibge_code)


@router.get("/{ibge_code}/employment", response_model=UnavailableSectionResponse)
async def employment(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_employment(client, ibge_code)


@router.get("/{ibge_code}/businesses", response_model=UnavailableSectionResponse)
async def businesses(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_businesses(client, ibge_code)


@router.get("/{ibge_code}/sectors", response_model=EconomicOverviewResponse)
async def sectors(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> EconomicOverviewResponse:
    return await service.get_sectors(client, ibge_code)


@router.get("/{ibge_code}/opportunities", response_model=EconomicOpportunitiesResponse)
async def opportunities(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> EconomicOpportunitiesResponse:
    return await service.get_opportunities(client, ibge_code)


@router.get("/{ibge_code}/trends", response_model=EconomicTrendsResponse)
async def trends(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> EconomicTrendsResponse:
    return await service.get_trends(client, ibge_code)
