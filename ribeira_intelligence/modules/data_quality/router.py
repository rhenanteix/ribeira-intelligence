"""Rotas de qualidade de dados."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...schemas import DataAvailabilityResponse
from . import service

router = APIRouter(prefix="/data-quality", tags=["data-quality"])


@router.get("/municipalities/{ibge_code}", response_model=DataAvailabilityResponse)
async def get_availability(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> DataAvailabilityResponse:
    return await service.check_availability(client, ibge_code)
