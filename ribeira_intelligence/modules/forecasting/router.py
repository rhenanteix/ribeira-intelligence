"""Rotas do Forecast Engine (Fase 7).

- ``POST /forecasts/generate``: protegido por API key quando ``API_KEY`` está
  configurada (mesmo padrão dos generates anteriores).
- Leitura (GET) consulta o banco próprio: projeções só existem depois de geradas.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy import select

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...core.exceptions import IntelligenceError
from ...core.security import require_write_key
from ...domain.entities import validate_ibge_code
from ...infrastructure.database.models import Forecast
from ...infrastructure.database.session import get_engine, get_session_factory
from ...schemas import (
    ForecastGenerateRequest,
    ForecastGenerateResponse,
    ForecastListResponse,
    ForecastResponse,
    SourceInfo,
)
from . import service

router = APIRouter(prefix="/forecasts", tags=["forecasts"])


def _engine(request: Request):
    return getattr(request.app.state, "db_engine", None) or get_engine()


def _source() -> SourceInfo:
    return SourceInfo(source="ribeira-data-hub")


@router.get("", response_model=ForecastListResponse)
async def list_all(
    request: Request,
    municipality_code: str | None = Query(default=None, description="Código IBGE com 7 dígitos"),
    indicator_id: str | None = Query(default=None),
) -> ForecastListResponse:
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        rows = await service.list_forecasts(
            session, municipality_code=municipality_code, indicator_id=indicator_id
        )
    items = [service.forecast_to_response(row) for row in rows]
    return ForecastListResponse(
        items=items,
        count=len(items),
        methodology=service.METHODOLOGY_FORECAST,
        forecastable_indicators=service.forecastable_today(),
        note=(
            "Nenhuma projeção gerada ainda — rode POST /api/v1/forecasts/generate."
            if not items
            else None
        ),
        source=_source(),
    )


@router.get("/municipalities/{ibge_code}", response_model=ForecastListResponse)
async def list_by_municipality(
    request: Request,
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    indicator_id: str | None = Query(default=None),
) -> ForecastListResponse:
    validate_ibge_code(ibge_code)
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        rows = await service.list_forecasts(
            session, municipality_code=ibge_code, indicator_id=indicator_id
        )
    items = [service.forecast_to_response(row) for row in rows]
    return ForecastListResponse(
        items=items,
        count=len(items),
        methodology=service.METHODOLOGY_FORECAST,
        forecastable_indicators=service.forecastable_today(),
        note=(
            "Nenhuma projeção gerada ainda para este município — rode POST /api/v1/forecasts/generate."
            if not items
            else None
        ),
        source=_source(),
    )


@router.get("/{forecast_id}", response_model=ForecastResponse)
async def get_one(
    request: Request,
    forecast_id: str = Path(..., description="UUID da projeção"),
) -> ForecastResponse:
    try:
        parsed = uuid.UUID(forecast_id)
    except ValueError:
        raise IntelligenceError(
            f"Projeção inválida: {forecast_id!r}. Esperado: UUID.",
            code="invalid_forecast_id",
            status_code=422,
        )
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        row = (await session.execute(select(Forecast).where(Forecast.id == parsed))).scalar_one_or_none()
    if row is None:
        raise IntelligenceError("Projeção não encontrada.", code="forecast_not_found", status_code=404)
    return service.forecast_to_response(row)


@router.post(
    "/generate",
    response_model=ForecastGenerateResponse,
    dependencies=[Depends(require_write_key)],
)
async def generate(
    request: Request,
    body: ForecastGenerateRequest,
    client: DataHubClient = Depends(get_data_hub_client),
) -> ForecastGenerateResponse:
    codes = body.municipalities or service.DEFAULT_MUNICIPALITIES
    for code in codes:
        validate_ibge_code(code)
    result = await service.run_generate_forecasts(
        client=client,
        engine=_engine(request),
        ibge_codes=codes,
        indicator_id=body.indicator_id,
        horizon=body.horizon,
        method=body.method,
    )
    return ForecastGenerateResponse(**result)
