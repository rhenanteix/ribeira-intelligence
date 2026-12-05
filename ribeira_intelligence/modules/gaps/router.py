"""Rotas de análise de lacunas (Fase 3): o que existe vs o que falta, por município."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...schemas import GapAnalysisResponse
from . import service

router = APIRouter(prefix="/gaps", tags=["gaps"])


@router.get("/{ibge_code}", response_model=GapAnalysisResponse)
async def gaps(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> GapAnalysisResponse:
    return await service.get_gaps(client, ibge_code)
