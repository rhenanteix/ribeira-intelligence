"""Rotas de inteligência turística (Fase 3).

Só indicadores Cadastur reais + demográficos/econômicos. Demanda, perfil do
visitante e sustentabilidade retornam ``unavailable`` com as fontes
necessárias — nunca valores estimados ou inventados.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...schemas import (
    TourismAccommodationResponse,
    TourismDemandResponse,
    TourismOpportunitiesResponse,
    TourismOverviewResponse,
    TourismSeasonalityResponse,
    TourismSupplyResponse,
    UnavailableSectionResponse,
)
from . import service

router = APIRouter(prefix="/tourism", tags=["tourism"])


@router.get("/{ibge_code}/overview", response_model=TourismOverviewResponse)
async def overview(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> TourismOverviewResponse:
    return await service.get_overview(client, ibge_code)


@router.get("/{ibge_code}/supply", response_model=TourismSupplyResponse)
async def supply(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> TourismSupplyResponse:
    return await service.get_supply(client, ibge_code)


@router.get("/{ibge_code}/demand", response_model=TourismDemandResponse)
async def demand(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> TourismDemandResponse:
    return await service.get_demand(client, ibge_code)


@router.get("/{ibge_code}/seasonality", response_model=TourismSeasonalityResponse)
async def seasonality(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> TourismSeasonalityResponse:
    return await service.get_seasonality(client, ibge_code)


@router.get("/{ibge_code}/visitor-profile", response_model=UnavailableSectionResponse)
async def visitor_profile(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_visitor_profile(client, ibge_code)


@router.get("/{ibge_code}/accommodation", response_model=TourismAccommodationResponse)
async def accommodation(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> TourismAccommodationResponse:
    return await service.get_accommodation(client, ibge_code)


@router.get("/{ibge_code}/opportunities", response_model=TourismOpportunitiesResponse)
async def opportunities(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> TourismOpportunitiesResponse:
    return await service.get_opportunities(client, ibge_code)


@router.get("/{ibge_code}/sustainability", response_model=UnavailableSectionResponse)
async def sustainability(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_sustainability(client, ibge_code)
