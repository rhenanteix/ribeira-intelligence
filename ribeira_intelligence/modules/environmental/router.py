"""Rotas de inteligência ambiental (Fase 5).

Sem indicador ambiental no catálogo do Hub, as seções retornam
disponibilidade e fontes necessárias — nunca diagnóstico conclusivo sem dados.
O overview traz contexto territorial real (geometria do Hub).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...schemas import EnvironmentalOverviewResponse, UnavailableSectionResponse
from . import service

router = APIRouter(prefix="/environmental", tags=["environmental"])


@router.get("/{ibge_code}/overview", response_model=EnvironmentalOverviewResponse)
async def overview(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> EnvironmentalOverviewResponse:
    return await service.get_overview(client, ibge_code)


@router.get("/{ibge_code}/land-use", response_model=UnavailableSectionResponse)
async def land_use(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_land_use(client, ibge_code)


@router.get("/{ibge_code}/protected-areas", response_model=UnavailableSectionResponse)
async def protected_areas(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_protected_areas(client, ibge_code)


@router.get("/{ibge_code}/water", response_model=UnavailableSectionResponse)
async def water(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_water(client, ibge_code)


@router.get("/{ibge_code}/sustainability", response_model=UnavailableSectionResponse)
async def sustainability(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_sustainability(client, ibge_code)
