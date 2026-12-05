"""Testes de integração de observabilidade (Fase 8): /metrics, readiness com
migrations e integrations/status com contadores do Data Hub."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.core.metrics import METRICS
from ribeira_intelligence.infrastructure.database.models import Base
from ribeira_intelligence.infrastructure.database.session import check_migrations


@pytest.fixture(autouse=True)
def _reset_metrics():
    METRICS.reset()
    yield
    METRICS.reset()


def test_metrics_expoe_contadores_apos_requisicoes(test_client):
    test_client.get("/health")  # /health não é contado
    test_client.get("/api/v1/territorial/municipalities")
    test_client.get("/api/v1/territorial/municipalities")
    resp = test_client.get("/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.headers["content-type"]
    body = resp.text
    assert "ribeira_http_requests_total" in body
    assert 'route="/api/v1/territorial/municipalities"' in body
    assert "ribeira_http_request_duration_seconds" in body
    assert "ribeira_data_hub_calls_total" in body  # chamadas ao Hub do fake
    # /health e /metrics não entram nos contadores.
    assert 'route="/health"' not in body
    assert 'route="/metrics"' not in body


def test_metrics_nao_conta_ibge_como_rota_distinta(test_client):
    test_client.get("/api/v1/territorial/3542602/profile")
    test_client.get("/api/v1/territorial/3514809/profile")
    body = test_client.get("/metrics").text
    assert 'route="/api/v1/territorial/{id}/profile"' in body
    assert "3542602" not in body
    assert "3514809" not in body


def test_integrations_status_traz_contadores_do_hub(test_client):
    # Com o cliente falso (override de teste), nenhuma chamada real ao Hub é
    # registrada — os campos existem e são consistentes (0 chamadas, sem taxa).
    body = test_client.get("/api/v1/system/integrations/status").json()
    assert body["reachable"] is True
    assert body["total_calls"] == 0
    assert body["error_count"] == 0
    assert body["recent_error_rate"] is None
    assert body["last_latency_ms"] == {}


async def test_chamadas_reais_ao_hub_alimentam_as_metricas():
    """Cliente real (stub via ASGITransport) registra chamadas e erros."""
    import httpx
    from fastapi import FastAPI

    from ribeira_intelligence.clients.data_hub.client import DataHubClient

    stub = FastAPI()

    @stub.get("/health/live")
    async def _live():
        return {"status": "ok"}

    @stub.get("/api/v1/indicators")
    async def _indicators():
        return []

    transport = httpx.ASGITransport(app=stub)
    async with DataHubClient(base_url="http://stub-hub", transport=transport) as client:
        await client.health_check()
        await client.list_indicators()
        stats = METRICS.data_hub_stats()
    assert stats["total_calls"] == 2
    assert stats["error_count"] == 0
    assert stats["recent_error_rate"] == 0.0
    assert stats["last_latency_ms"], "esperava latência registrada da última chamada"


async def test_check_migrations_sem_tabela_retorna_nao_ok():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        result = await check_migrations(engine)
    finally:
        await engine.dispose()
    assert result["ok"] is False
    assert result["applied"] is None
    assert "alembic upgrade head" in (result["detail"] or "")


async def test_check_migrations_com_revisao_aplicada():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
            await conn.execute(text("INSERT INTO alembic_version VALUES ('0007_phase7')"))
        result = await check_migrations(engine)
    finally:
        await engine.dispose()
    assert result["ok"] is True
    assert result["applied"] == "0007_phase7"
    assert result["detail"] is None


async def test_check_migrations_revisao_desatualizada():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
            await conn.execute(text("INSERT INTO alembic_version VALUES ('0001_initial')"))
        result = await check_migrations(engine)
    finally:
        await engine.dispose()
    assert result["ok"] is False
    assert "0001_initial" in (result["detail"] or "")
