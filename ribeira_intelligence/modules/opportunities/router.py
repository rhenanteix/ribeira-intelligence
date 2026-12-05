"""Rotas do Opportunity Engine (Fase 4).

Mesmo padrão dos insights: leitura no banco próprio, geração via
``POST /opportunities/generate`` (protegido por API key quando configurada)
ou flow Prefect. Categorias sem evidência suficiente aparecem em
``unavailable`` na listagem — nunca como oportunidade inventada.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy import select

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...core.exceptions import IntelligenceError
from ...core.security import require_write_key
from ...domain.entities import validate_ibge_code, validate_lifecycle_status
from ...infrastructure.database.models import OpportunityRecord
from ...infrastructure.database.session import get_engine, get_session_factory
from ...schemas import (
    GenerateRequest,
    GenerateResponse,
    OpportunityListResponse,
    SourceInfo,
)
from ...schemas import (
    OpportunityRecord as OpportunityRecordSchema,
)
from . import service

router = APIRouter(prefix="/opportunities", tags=["opportunities"])


def _engine(request: Request):
    return getattr(request.app.state, "db_engine", None) or get_engine()


def _source() -> SourceInfo:
    return SourceInfo(source="ribeira-data-hub")


@router.get("", response_model=OpportunityListResponse)
async def list_all(
    request: Request,
    municipality_code: str | None = Query(default=None, description="Código IBGE com 7 dígitos"),
    category: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    status: str = Query(default="active", description="active | superseded | expired"),
) -> OpportunityListResponse:
    validate_lifecycle_status(status)
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        rows = await service.list_opportunities(
            session,
            municipality_code=municipality_code,
            category=category,
            priority=priority,
            status=status,
        )
    items = [service.opportunity_to_response(row) for row in rows]
    return OpportunityListResponse(
        items=items,
        count=len(items),
        methodology=service.METHODOLOGY_OPPORTUNITIES,
        unavailable=service.unavailable_opportunity_categories(),
        note=(
            "Nenhuma oportunidade gerada ainda — rode POST /api/v1/opportunities/generate."
            if not items and status == "active"
            else None
        ),
        source=_source(),
    )


@router.get("/municipalities/{ibge_code}", response_model=OpportunityListResponse)
async def list_by_municipality(
    request: Request,
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    status: str = Query(default="active"),
) -> OpportunityListResponse:
    validate_ibge_code(ibge_code)
    validate_lifecycle_status(status)
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        rows = await service.list_opportunities(session, municipality_code=ibge_code, status=status)
    items = [service.opportunity_to_response(row) for row in rows]
    return OpportunityListResponse(
        items=items,
        count=len(items),
        methodology=service.METHODOLOGY_OPPORTUNITIES,
        unavailable=service.unavailable_opportunity_categories(),
        note=(
            "Nenhuma oportunidade gerada ainda para este município — rode POST /api/v1/opportunities/generate."
            if not items and status == "active"
            else None
        ),
        source=_source(),
    )


@router.get("/{opportunity_id}", response_model=OpportunityRecordSchema)
async def get_one(
    request: Request,
    opportunity_id: str = Path(..., description="UUID da oportunidade"),
) -> OpportunityRecordSchema:
    try:
        parsed = uuid.UUID(opportunity_id)
    except ValueError:
        raise IntelligenceError(
            f"Oportunidade inválida: {opportunity_id!r}. Esperado: UUID.",
            code="invalid_opportunity_id",
            status_code=422,
        )
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        row = (
            await session.execute(select(OpportunityRecord).where(OpportunityRecord.id == parsed))
        ).scalar_one_or_none()
    if row is None:
        raise IntelligenceError("Oportunidade não encontrada.", code="opportunity_not_found", status_code=404)
    return service.opportunity_to_response(row)


@router.post(
    "/generate",
    response_model=GenerateResponse,
    dependencies=[Depends(require_write_key)],
)
async def generate(
    request: Request,
    body: GenerateRequest,
    client: DataHubClient = Depends(get_data_hub_client),
) -> GenerateResponse:
    codes = body.municipalities or service.DEFAULT_MUNICIPALITIES
    for code in codes:
        validate_ibge_code(code)
    result = await service.run_generate_opportunities(
        client=client, engine=_engine(request), ibge_codes=codes
    )
    return GenerateResponse(**result)
