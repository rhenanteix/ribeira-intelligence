"""Rotas do Insights Engine (Fase 4).

Leitura (GET) consulta o banco próprio: insights só existem depois de
gerados — ``POST /insights/generate`` (protegido por API key quando
``API_KEY`` está configurada) ou o flow Prefect de geração recorrente.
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
from ...infrastructure.database.models import Insight
from ...infrastructure.database.session import get_engine, get_session_factory
from ...schemas import (
    GenerateRequest,
    GenerateResponse,
    InsightListResponse,
    InsightResponse,
    SourceInfo,
)
from . import service

router = APIRouter(prefix="/insights", tags=["insights"])


def _engine(request: Request):
    return getattr(request.app.state, "db_engine", None) or get_engine()


def _source() -> SourceInfo:
    return SourceInfo(source="ribeira-data-hub")


@router.get("", response_model=InsightListResponse)
async def list_all(
    request: Request,
    municipality_code: str | None = Query(default=None, description="Código IBGE com 7 dígitos"),
    category: str | None = Query(default=None),
    type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    status: str = Query(default="active", description="active | superseded | expired"),
) -> InsightListResponse:
    validate_lifecycle_status(status)
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        rows = await service.list_insights(
            session,
            municipality_code=municipality_code,
            category=category,
            type=type,
            severity=severity,
            status=status,
        )
    items = [service.insight_to_response(row) for row in rows]
    return InsightListResponse(
        items=items,
        count=len(items),
        methodology=service.METHODOLOGY_INSIGHTS,
        note=(
            "Nenhum insight gerado ainda — rode POST /api/v1/insights/generate."
            if not items and status == "active"
            else None
        ),
        source=_source(),
    )


@router.get("/municipalities/{ibge_code}", response_model=InsightListResponse)
async def list_by_municipality(
    request: Request,
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    status: str = Query(default="active"),
) -> InsightListResponse:
    validate_ibge_code(ibge_code)
    validate_lifecycle_status(status)
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        rows = await service.list_insights(session, municipality_code=ibge_code, status=status)
    items = [service.insight_to_response(row) for row in rows]
    return InsightListResponse(
        items=items,
        count=len(items),
        methodology=service.METHODOLOGY_INSIGHTS,
        note=(
            "Nenhum insight gerado ainda para este município — rode POST /api/v1/insights/generate."
            if not items and status == "active"
            else None
        ),
        source=_source(),
    )


@router.get("/{insight_id}", response_model=InsightResponse)
async def get_one(
    request: Request,
    insight_id: str = Path(..., description="UUID do insight"),
) -> InsightResponse:
    try:
        parsed = uuid.UUID(insight_id)
    except ValueError:
        raise IntelligenceError(f"Insight inválido: {insight_id!r}. Esperado: UUID.", code="invalid_insight_id", status_code=422)
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        row = (await session.execute(select(Insight).where(Insight.id == parsed))).scalar_one_or_none()
    if row is None:
        raise IntelligenceError("Insight não encontrado.", code="insight_not_found", status_code=404)
    return service.insight_to_response(row)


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
    result = await service.run_generate_insights(client=client, engine=_engine(request), ibge_codes=codes)
    return GenerateResponse(**result)
