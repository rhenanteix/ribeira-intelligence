"""Rotas de inteligência educacional (Fase 5).

Sem indicador educacional no catálogo do Hub, todos os endpoints retornam
disponibilidade/cobertura e fontes necessárias — nunca valor inventado.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...schemas import (
    EconomicOpportunitiesResponse,
    EducationOverviewResponse,
    EducationSkillsGapResponse,
    UnavailableSectionResponse,
)
from . import service

router = APIRouter(prefix="/education", tags=["education"])


@router.get("/{ibge_code}/overview", response_model=EducationOverviewResponse)
async def overview(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> EducationOverviewResponse:
    return await service.get_overview(client, ibge_code)


@router.get("/{ibge_code}/institutions", response_model=UnavailableSectionResponse)
async def institutions(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_institutions(client, ibge_code)


@router.get("/{ibge_code}/courses", response_model=UnavailableSectionResponse)
async def courses(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> UnavailableSectionResponse:
    return await service.get_courses(client, ibge_code)


@router.get("/{ibge_code}/opportunities", response_model=EconomicOpportunitiesResponse)
async def opportunities(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> EconomicOpportunitiesResponse:
    return await service.get_opportunities(client, ibge_code)


@router.get("/{ibge_code}/skills-gap", response_model=EducationSkillsGapResponse)
async def skills_gap(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> EducationSkillsGapResponse:
    return await service.get_skills_gap(client, ibge_code)
