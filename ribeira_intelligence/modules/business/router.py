"""Rotas de inteligência empresarial (Fase 3).

Com os dados que existem (VAB setorial, HHI, PIB). Maturidade digital e
necessidades de capacitação retornam ``unavailable`` — dependem do Ribeira
Readiness e de fontes empresariais fora do catálogo.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...schemas import (
    BusinessMarketGapsResponse,
    BusinessOverviewResponse,
    UnavailableSectionResponse,
)
from . import service

router = APIRouter(prefix="/business", tags=["business"])


@router.get("/{ibge_code}/overview", response_model=BusinessOverviewResponse)
async def overview(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> BusinessOverviewResponse:
    return await service.get_overview(client, ibge_code)


@router.get("/{ibge_code}/segments", response_model=BusinessOverviewResponse)
async def segments(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> BusinessOverviewResponse:
    return await service.get_segments(client, ibge_code)


@router.get("/{ibge_code}/digital-maturity", response_model=UnavailableSectionResponse)
async def digital_maturity(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_digital_maturity(client, ibge_code)


@router.get("/{ibge_code}/market-gaps", response_model=BusinessMarketGapsResponse)
async def market_gaps(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> BusinessMarketGapsResponse:
    return await service.get_market_gaps(client, ibge_code)


@router.get("/{ibge_code}/opportunities", response_model=BusinessMarketGapsResponse)
async def opportunities(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> BusinessMarketGapsResponse:
    return await service.get_opportunities(client, ibge_code)


@router.get("/{ibge_code}/training-needs", response_model=UnavailableSectionResponse)
async def training_needs(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_training_needs(client, ibge_code)
