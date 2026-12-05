"""Rotas de sistema: saúde da integração, disponibilidade e refresh manual.

- ``/system/data-availability`` reutiliza o serviço de qualidade de dados.
- ``/system/integrations/status`` consulta o Hub ao vivo (sem expor credenciais).
- ``/system/refresh-availability`` dispara o refresh (mesma lógica do flow
  Prefect) e grava snapshots + run no banco próprio; protegido por API key
  quando ``API_KEY`` está configurada.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Request

from ...clients.data_hub.client import DataHubClient
from ...core.config import get_settings
from ...core.dependencies import get_data_hub_client
from ...core.exceptions import DataHubError
from ...core.metrics import METRICS
from ...core.security import require_write_key
from ...infrastructure.database.session import check_database, check_migrations, get_engine
from ...schemas import (
    ComponentStatus,
    DataAvailabilityResponse,
    IntegrationStatusResponse,
    ReadinessResponse,
    RefreshResponse,
)
from ...workflows.refresh_availability import run_refresh
from ..data_quality import service as dq_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/data-availability", response_model=DataAvailabilityResponse)
async def data_availability(
    ibge_code: str = Query(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> DataAvailabilityResponse:
    return await dq_service.check_availability(client, ibge_code)


@router.get("/integrations/status", response_model=IntegrationStatusResponse)
async def integrations_status(
    client: DataHubClient = Depends(get_data_hub_client),
) -> IntegrationStatusResponse:
    settings = get_settings()
    stats = METRICS.data_hub_stats()
    try:
        result = await client.health_check()
        return IntegrationStatusResponse(
            data_hub_base_url=settings.data_hub_base_url,
            reachable=bool(result.get("reachable")),
            status=result.get("status"),
            latency_ms=result.get("latency_ms"),
            checked_at=datetime.now(timezone.utc),
            total_calls=int(stats["total_calls"]),
            error_count=int(stats["error_count"]),
            recent_error_rate=stats["recent_error_rate"],  # type: ignore[arg-type]
            last_latency_ms=dict(stats["last_latency_ms"]),  # type: ignore[arg-type]
        )
    except DataHubError as exc:
        return IntegrationStatusResponse(
            data_hub_base_url=settings.data_hub_base_url,
            reachable=False,
            checked_at=datetime.now(timezone.utc),
            detail=exc.message,
            total_calls=int(stats["total_calls"]),
            error_count=int(stats["error_count"]),
            recent_error_rate=stats["recent_error_rate"],  # type: ignore[arg-type]
            last_latency_ms=dict(stats["last_latency_ms"]),  # type: ignore[arg-type]
        )


@router.post(
    "/refresh-availability",
    response_model=RefreshResponse,
    dependencies=[Depends(require_write_key)],
)
async def refresh_availability(
    request: Request,
    ibge_codes: list[str] | None = Query(default=None, description="Códigos IBGE; padrão: Registro e Eldorado"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> RefreshResponse:
    codes = ibge_codes or ["3542602", "3514809"]
    engine = getattr(request.app.state, "db_engine", None) or get_engine()
    result = await run_refresh(client=client, engine=engine, ibge_codes=codes)
    return RefreshResponse(**result)


@router.get("/readiness", response_model=ReadinessResponse)
async def readiness(
    request: Request, client: DataHubClient = Depends(get_data_hub_client)
) -> ReadinessResponse:
    """Readiness (Fase 8): banco é obrigatório; Hub degradado não bloqueia
    (reportado); migrations aplicadas são verificadas (revisão == head)."""
    engine = getattr(request.app.state, "db_engine", None)
    db_ok = await check_database(engine)
    components: dict[str, ComponentStatus] = {
        "database": ComponentStatus(
            status="ok" if db_ok else "unavailable",
            detail=None if db_ok else "Não foi possível conectar ao banco de dados.",
        )
    }
    if db_ok:
        migration = await check_migrations(engine)
        components["migrations"] = ComponentStatus(
            status="ok" if migration["ok"] else "unavailable",
            detail=migration["detail"],  # type: ignore[arg-type]
        )
    try:
        result = await client.health_check()
        components["data_hub"] = ComponentStatus(
            status="ok" if result.get("reachable") else "unavailable",
            latency_ms=result.get("latency_ms"),
        )
    except DataHubError as exc:
        components["data_hub"] = ComponentStatus(status="unavailable", detail=exc.message)

    if not db_ok:
        status = "not_ready"
    elif any(c.status != "ok" for c in components.values()):
        status = "degraded"
    else:
        status = "ready"
    return ReadinessResponse(status=status, components=components)
