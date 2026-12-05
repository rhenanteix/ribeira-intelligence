"""Testes de integração de segurança por escopo (Fase 8).

Prova, via HTTP, que a chave de leitura não escreve, a chave de escrita
escreve, a chave legada continua com acesso total e o evento de auditoria
do middleware registra o escopo sem vazar o valor da chave.
"""

import logging
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

import ribeira_intelligence.core.security as security
from ribeira_intelligence.core.dependencies import get_data_hub_client
from ribeira_intelligence.infrastructure.database.models import Base
from ribeira_intelligence.main import create_app
from tests.conftest import TourismFakeDataHubClient


@pytest.fixture
async def sqlite_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
def scoped_client(sqlite_engine, monkeypatch):
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: SimpleNamespace(
            api_key="", api_read_key="leitura-123", api_write_key="escrita-123", rate_limit_per_minute=300
        ),
    )
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: TourismFakeDataHubClient()
    app.state.db_engine = sqlite_engine
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_chave_de_leitura_nao_gera_insights(scoped_client):
    resp = scoped_client.post(
        "/api/v1/insights/generate",
        json={"municipalities": ["3542602"]},
        headers={"X-API-Key": "leitura-123"},
    )
    assert resp.status_code == 401


def test_chave_de_escrita_gera_insights(scoped_client):
    resp = scoped_client.post(
        "/api/v1/insights/generate",
        json={"municipalities": ["3542602"]},
        headers={"X-API-Key": "escrita-123"},
    )
    assert resp.status_code == 200


def test_generate_sem_chave_da_401_com_chaves_configuradas(scoped_client):
    resp = scoped_client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]})
    assert resp.status_code == 401


def test_chave_legada_tem_acesso_total(sqlite_engine, monkeypatch):
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: SimpleNamespace(
            api_key="legada-123", api_read_key="leitura-123", api_write_key="escrita-123",
            rate_limit_per_minute=300,
        ),
    )
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: TourismFakeDataHubClient()
    app.state.db_engine = sqlite_engine
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/insights/generate",
            json={"municipalities": ["3542602"]},
            headers={"X-API-Key": "legada-123"},
        )
    assert resp.status_code == 200
    app.dependency_overrides.clear()


def test_auditoria_registra_escopo_sem_vazar_chave(scoped_client, caplog):
    with caplog.at_level(logging.INFO, logger="ribeira_intelligence.audit"):
        scoped_client.post(
            "/api/v1/insights/generate",
            json={"municipalities": ["3542602"]},
            headers={"X-API-Key": "escrita-123"},
        )
    assert caplog.records, "esperava ao menos um evento de auditoria"
    texto = " ".join(getattr(r, "audit_action", "") + " " + getattr(r, "actor_scope", "") for r in caplog.records)
    assert "write" in texto
    assert "escrita-123" not in texto
    assert "escrita-123" not in caplog.text


def test_status_invalido_na_listagem_da_422(scoped_client):
    assert scoped_client.get("/api/v1/insights", params={"status": "bogus"}).status_code == 422
    assert scoped_client.get("/api/v1/opportunities", params={"status": "bogus"}).status_code == 422
    assert scoped_client.get("/api/v1/insights", params={"status": "expired"}).status_code == 200


def test_benchmark_com_muitos_municipios_da_422(scoped_client):
    codes = [f"35426{i:02d}" for i in range(51)]
    resp = scoped_client.post(
        "/api/v1/benchmark/compare",
        json={"municipalities": codes, "indicators": ["municipality_gdp"]},
    )
    assert resp.status_code == 422
