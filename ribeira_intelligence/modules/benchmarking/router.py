"""Rotas de benchmark territorial (Fase 2)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...schemas import BenchmarkRequest, BenchmarkResponse, RankingsResponse
from . import service

router = APIRouter(prefix="/benchmark", tags=["benchmark"])


@router.post("/compare", response_model=BenchmarkResponse)
async def compare_municipalities(
    payload: BenchmarkRequest,
    client: DataHubClient = Depends(get_data_hub_client),
) -> BenchmarkResponse:
    return await service.compare(
        client,
        municipalities=payload.municipalities,
        indicators=payload.indicators,
        reference_year=payload.reference_year,
        normalization=payload.normalization,
    )


@router.get("/rankings", response_model=RankingsResponse)
async def get_rankings(
    indicator: str = Query(..., description="Código do indicador, ex.: municipality_gdp_per_capita"),
    municipalities: str = Query(..., description="Códigos IBGE separados por vírgula, ex.: 3542602,3514809"),
    reference_year: int | None = Query(default=None, ge=1900, le=2100),
    client: DataHubClient = Depends(get_data_hub_client),
) -> RankingsResponse:
    codes = [code.strip() for code in municipalities.split(",") if code.strip()]
    return await service.rankings(client, indicator, codes, reference_year)
