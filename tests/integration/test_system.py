"""Testes de integração: sistema, saúde e qualidade de dados."""

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.infrastructure.database.session import check_database


def test_health_nao_depende_de_banco_nem_hub(test_client):
    resp = test_client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "ribeira-intelligence", "version": "0.1.0"}


def test_ready_banco_fora_retorna_not_ready(test_client):
    # Sem engine em app.state e sem Postgres em localhost:5432 -> banco fora.
    resp = test_client.get("/ready")
    assert resp.status_code == 200  # o corpo carrega o status; o /health é o liveness
    body = resp.json()
    assert body["status"] == "not_ready"
    assert body["components"]["database"]["status"] == "unavailable"
    assert body["components"]["data_hub"]["status"] == "ok"


async def test_ready_banco_ok_com_sqlite():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        assert await check_database(engine) is True
    finally:
        await engine.dispose()


async def test_check_database_falha_com_url_invalida():
    engine = create_async_engine("postgresql+psycopg://ninguem:nada@localhost:59999/nada")
    try:
        assert await check_database(engine) is False
    finally:
        await engine.dispose()


def test_integrations_status(test_client):
    resp = test_client.get("/api/v1/system/integrations/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["reachable"] is True
    assert body["status"] == "ok"
    assert "data_hub_base_url" in body


def test_integrations_status_hub_fora(test_client, fake_client):
    fake_client.mode = "unavailable"
    resp = test_client.get("/api/v1/system/integrations/status")
    assert resp.status_code == 200
    assert resp.json()["reachable"] is False


def test_data_availability_cobertura(test_client):
    resp = test_client.get("/api/v1/system/data-availability", params={"ibge_code": "3542602"})
    assert resp.status_code == 200
    body = resp.json()
    # Catálogo sintético: 4 indicadores; 2 disponíveis, 1 sem valor, 1 ausente.
    assert body["total_indicators"] == 4
    assert body["available"] == 2
    assert body["unavailable"] == 2
    assert body["coverage"] == pytest.approx(0.5)
    missing = next(i for i in body["items"] if i["indicator"] == "formal_employment")
    assert missing["status"] == "unavailable"


def test_data_quality_endpoint(test_client):
    resp = test_client.get("/api/v1/data-quality/municipalities/3542602")
    assert resp.status_code == 200
    assert resp.json()["municipality_code"] == "3542602"


def test_openapi_expoe_endpoints(test_client):
    resp = test_client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]
    for esperado in (
        "/api/v1/territorial/municipalities",
        "/api/v1/territorial/{ibge_code}/profile",
        "/api/v1/system/data-availability",
        "/api/v1/system/integrations/status",
        "/health",
        "/ready",
    ):
        assert esperado in paths, esperado
