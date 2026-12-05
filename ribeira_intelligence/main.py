"""Ponto de entrada FastAPI do Ribeira Intelligence (Fase 1).

- ``GET /health``: liveness, sem depender de banco ou Data Hub.
- ``GET /ready``: readiness (banco obrigatório; Hub reportado, não bloqueante).
- ``GET /docs``: OpenAPI.
- ``/api/v1/...``: territorial, data-quality e system.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from .core.audit import audit_event
from .core.config import get_settings
from .core.dependencies import build_data_hub_client, get_data_hub_client
from .core.exceptions import register_exception_handlers
from .core.logging import new_request_id, request_id_var, setup_logging
from .core.metrics import METRICS, normalize_route
from .core.security import RateLimiter, resolve_scope
from .infrastructure.database.session import dispose_engine
from .modules.benchmarking.router import router as benchmarking_router
from .modules.business.router import router as business_router
from .modules.data_quality.router import router as data_quality_router
from .modules.economic.router import router as economic_router
from .modules.education.router import router as education_router
from .modules.environmental.router import router as environmental_router
from .modules.forecasting.router import router as forecasting_router
from .modules.gaps.router import router as gaps_router
from .modules.geospatial.router import router as geospatial_router
from .modules.insights.router import router as insights_router
from .modules.opportunities.router import router as opportunities_router
from .modules.reports.router import router as reports_router
from .modules.scoring.router import router as scoring_router
from .modules.system.router import readiness as readiness_endpoint
from .modules.system.router import router as system_router
from .modules.territorial.router import router as territorial_router
from .modules.tourism.router import router as tourism_router
from .schemas import HealthResponse

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    setup_logging(settings.log_level)
    app.state.data_hub_client = build_data_hub_client()
    app.state.rate_limiter = RateLimiter(settings.rate_limit_per_minute)
    logger.info("ribeira-intelligence iniciado (data_hub=%s)", settings.data_hub_base_url)
    try:
        yield
    finally:
        client = getattr(app.state, "data_hub_client", None)
        if client is not None:
            await client.aclose()
        await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Ribeira Intelligence",
        description=(
            "Backend de inteligência territorial do ecossistema Ribeira Smart. "
            "Consome o Ribeira Data Hub e transforma dados estruturados em inteligência "
            "estratégica. Sem frontend neste repositório."
        ),
        version=settings.app_version,
        lifespan=lifespan,
    )
    register_exception_handlers(app)

    @app.middleware("http")
    async def _request_id_and_rate_limit(request: Request, call_next):
        request_id_var.set(request.headers.get("X-Request-ID") or new_request_id())
        started = time.monotonic()
        # Rate limit básico (exceto health/ready/docs/metrics).
        if request.url.path not in {"/health", "/ready", "/docs", "/openapi.json", "/redoc", "/metrics"}:
            limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
            if limiter is not None:
                client_ip = request.client.host if request.client else "unknown"
                if not limiter.check(client_ip):
                    return JSONResponse(
                        status_code=429,
                        content={"error": {"code": "rate_limited", "message": "Muitas requisições."}},
                    )
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id_var.get()
        # Métricas (Fase 8): /health e /metrics não são contados (auto-inflação).
        if request.url.path not in {"/health", "/metrics"}:
            METRICS.record_request(
                request.method,
                normalize_route(request.url.path),
                response.status_code,
                time.monotonic() - started,
            )
        # Auditoria (Fase 8): toda operação de escrita gera um evento com o
        # escopo da chave — nunca o valor da chave (ver core/audit.py).
        if request.method == "POST" and any(
            request.url.path.endswith(suffix)
            for suffix in ("/generate", "/refresh-availability", "/calculate")
        ):
            scope = resolve_scope(request.headers.get("X-API-Key"))
            METRICS.record_write_operation(request.url.path.rsplit("/", 1)[-1])
            audit_event(
                f"{request.method} {request.url.path}",
                scope=scope or "none",
                request_id=request_id_var.get(),
                status_code=response.status_code,
            )
        return response

    @app.get("/metrics", tags=["system"], include_in_schema=False)
    async def metrics() -> PlainTextResponse:
        """Métricas Prometheus (contadores e histogramas em memória).

        Sem autenticação por padrão (métricas operacionais, sem dado de
        negócio nem segredo). Em produção, restrinja o acesso na rede/reverse
        proxy — ver docs/SECURITY.md.
        """
        return PlainTextResponse(METRICS.render_prometheus(), media_type="text/plain; version=0.0.4")

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", service=settings.app_name, version=settings.app_version)

    @app.get("/ready", tags=["system"])
    async def ready(request: Request, client=Depends(get_data_hub_client)):
        return await readiness_endpoint(request, client)

    app.include_router(territorial_router, prefix="/api/v1")
    app.include_router(benchmarking_router, prefix="/api/v1")
    app.include_router(economic_router, prefix="/api/v1")
    app.include_router(tourism_router, prefix="/api/v1")
    app.include_router(business_router, prefix="/api/v1")
    app.include_router(education_router, prefix="/api/v1")
    app.include_router(environmental_router, prefix="/api/v1")
    app.include_router(gaps_router, prefix="/api/v1")
    app.include_router(geospatial_router, prefix="/api/v1")
    app.include_router(scoring_router, prefix="/api/v1")
    app.include_router(forecasting_router, prefix="/api/v1")
    app.include_router(reports_router, prefix="/api/v1")
    app.include_router(insights_router, prefix="/api/v1")
    app.include_router(opportunities_router, prefix="/api/v1")
    app.include_router(data_quality_router, prefix="/api/v1")
    app.include_router(system_router, prefix="/api/v1")
    return app


app = create_app()
