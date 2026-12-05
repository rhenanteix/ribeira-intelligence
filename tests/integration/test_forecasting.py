"""Testes de integração do Forecast Engine (Fase 7) — via HTTP.

Dados SINTÉTICOS (fixtures). A série sintética do Hub tem 3 observações
anuais: só naive e suavização exponencial são elegíveis; linear exige 4.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.core.dependencies import get_data_hub_client
from ribeira_intelligence.infrastructure.database.models import Base
from ribeira_intelligence.main import create_app
from tests.conftest import FakeDataHubClient, TourismFakeDataHubClient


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
def forecast_client(sqlite_engine):
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: TourismFakeDataHubClient()
    app.state.db_engine = sqlite_engine
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


class LongSeriesFakeClient(TourismFakeDataHubClient):
    """Série sintética longa (6 anos) para testar regressão linear e backtest."""

    async def get_indicator_history(self, indicator_code, territory=None, limit=100):
        self.calls.append("get_indicator_history")
        if indicator_code == "population_estimate" and territory == "3542602":
            return [
                {"period": "2019", "value": 55000},
                {"period": "2020", "value": 56000},
                {"period": "2021", "value": 57000},
                {"period": "2022", "value": 58000},
                {"period": "2023", "value": 59000},
                {"period": "2024", "value": 60000},
            ]
        return await super().get_indicator_history(indicator_code, territory, limit)


@pytest.fixture
def long_series_client(sqlite_engine):
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: LongSeriesFakeClient()
    app.state.db_engine = sqlite_engine
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_get_forecasts_vazio_antes_de_gerar(forecast_client):
    resp = forecast_client.get("/api/v1/forecasts")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 0
    assert body["note"] is not None
    assert body["forecastable_indicators"], "a lista de indicadores projetáveis deve existir"
    pop = next(i for i in body["forecastable_indicators"] if i["indicator_id"] == "population_estimate")
    assert pop["eligible_methods"] == ["naive", "exponential_smoothing"]


def test_post_generate_serie_curta_usa_naive_ou_ses(forecast_client):
    resp = forecast_client.post(
        "/api/v1/forecasts/generate",
        json={"municipalities": ["3542602"], "indicator_id": "population_estimate", "horizon": 2},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "completed"
    assert len(body["forecasts"]) == 1
    item = body["forecasts"][0]
    assert item["status"] == "completed"
    assert item["method"] in {"naive", "exponential_smoothing"}

    detail = forecast_client.get(f"/api/v1/forecasts/{item['forecast_id']}")
    assert detail.status_code == 200
    forecast = detail.json()
    assert len(forecast["observed"]) == 3  # série sintética: 2022-2024
    assert len(forecast["predicted"]) == 2
    assert forecast["predicted"][0]["period"] == "2025"
    assert forecast["predicted"][1]["period"] == "2026"
    assert forecast["backtest"] is not None
    assert forecast["backtest"]["rmse"] is not None
    # Observado e previsto claramente separados.
    assert all("kind" not in p or p["kind"] != "predicted" for p in forecast["observed"])


def test_post_generate_metodo_linear_inelegivel_em_serie_curta(forecast_client):
    resp = forecast_client.post(
        "/api/v1/forecasts/generate",
        json={
            "municipalities": ["3542602"],
            "indicator_id": "population_estimate",
            "horizon": 2,
            "method": "linear",
        },
    )
    assert resp.status_code == 200
    item = resp.json()["forecasts"][0]
    assert item["status"] == "ineligible"
    assert "4" in (item["ineligibility_reason"] or "")

    detail = forecast_client.get(f"/api/v1/forecasts/{item['forecast_id']}")
    forecast = detail.json()
    assert forecast["status"] == "ineligible"
    assert forecast["predicted"] == []
    assert len(forecast["observed"]) == 3


def test_post_generate_arima_inelegivel(long_series_client):
    resp = long_series_client.post(
        "/api/v1/forecasts/generate",
        json={
            "municipalities": ["3542602"],
            "indicator_id": "population_estimate",
            "horizon": 2,
            "method": "arima",
        },
    )
    assert resp.status_code == 200
    item = resp.json()["forecasts"][0]
    assert item["status"] == "ineligible"
    assert "ARIMA" in (item["ineligibility_reason"] or "")


def test_post_generate_serie_longa_escolhe_linear_com_backtest_zero(long_series_client):
    resp = long_series_client.post(
        "/api/v1/forecasts/generate",
        json={"municipalities": ["3542602"], "indicator_id": "population_estimate", "horizon": 2},
    )
    assert resp.status_code == 200
    item = resp.json()["forecasts"][0]
    assert item["status"] == "completed"
    assert item["method"] == "linear"  # série perfeitamente linear (1000/ano)

    detail = long_series_client.get(f"/api/v1/forecasts/{item['forecast_id']}")
    forecast = detail.json()
    assert forecast["predicted"][0]["value"] == pytest.approx(61000.0)
    assert forecast["predicted"][1]["value"] == pytest.approx(62000.0)
    assert forecast["backtest"]["rmse"] == pytest.approx(0.0)


def test_get_forecasts_por_municipio_e_404(forecast_client):
    forecast_client.post(
        "/api/v1/forecasts/generate",
        json={"municipalities": ["3542602"], "indicator_id": "municipality_gdp", "horizon": 1},
    )
    resp = forecast_client.get("/api/v1/forecasts/municipalities/3542602")
    assert resp.status_code == 200
    assert resp.json()["count"] == 1

    resp = forecast_client.get("/api/v1/forecasts/municipalities/3514809")
    assert resp.json()["count"] == 0

    resp = forecast_client.get("/api/v1/forecasts/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404
    resp = forecast_client.get("/api/v1/forecasts/nao-e-uuid")
    assert resp.status_code == 422


def test_generate_ibge_invalido_422(forecast_client):
    resp = forecast_client.post(
        "/api/v1/forecasts/generate",
        json={"municipalities": ["123"], "indicator_id": "population_estimate"},
    )
    assert resp.status_code == 422


def test_generate_hub_fora_da_502(sqlite_engine):
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: FakeDataHubClient(mode="unavailable")
    app.state.db_engine = sqlite_engine
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/forecasts/generate",
            json={"municipalities": ["3542602"], "indicator_id": "population_estimate"},
        )
    assert resp.status_code == 502
    app.dependency_overrides.clear()
