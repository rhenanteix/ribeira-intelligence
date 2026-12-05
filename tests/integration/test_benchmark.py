"""Testes de integração do Benchmark Engine (Fase 2, dados sintéticos)."""

import pytest
from fastapi.testclient import TestClient

from ribeira_intelligence.core.dependencies import get_data_hub_client
from ribeira_intelligence.main import create_app
from tests.conftest import FakeDataHubClient


@pytest.fixture
def unavailable_client():
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: FakeDataHubClient(mode="unavailable")
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_compare_populacao_registro_eldorado(test_client):
    resp = test_client.post(
        "/api/v1/benchmark/compare",
        json={
            "municipalities": ["3542602", "3514809"],
            "indicators": ["population_estimate"],
            "normalization": "min_max",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["municipalities"] == ["3542602", "3514809"]
    result = body["indicators"][0]
    assert result["reference_period"] == "2024"
    assert result["values"] == {"3542602": 60000.0, "3514809": 16000.0}
    assert result["ranking"] == ["3542602", "3514809"]
    assert result["regional_mean"] == 38000.0
    assert result["deviations_from_mean"]["3542602"] == pytest.approx(57.89, abs=0.01)
    assert result["deviations_from_mean"]["3514809"] == pytest.approx(-57.89, abs=0.01)
    assert result["normalized_values"] == {"3542602": 1.0, "3514809": 0.0}
    assert result["percentiles"]["3542602"] == 100.0
    assert result["status"] == "available"
    assert body["methodology"]


def test_compare_ano_de_referencia_e_per_capita(test_client):
    resp = test_client.post(
        "/api/v1/benchmark/compare",
        json={
            "municipalities": ["3542602", "3514809"],
            "indicators": ["municipality_gdp"],
            "reference_year": 2023,
        },
    )
    assert resp.status_code == 200, resp.text
    result = resp.json()["indicators"][0]
    assert result["reference_period"] == "2023"
    assert result["values"] == {"3542602": 1_100_000_000.0, "3514809": 330_000_000.0}
    # Per capita do PIB no mesmo período (PIB / estimativa populacional).
    assert result["per_capita_values"]["3542602"] == pytest.approx(1_100_000_000 / 59000)
    assert result["per_capita_values"]["3514809"] == pytest.approx(330_000_000 / 15500)


def test_compare_indicador_indisponivel_nao_inventa_valor(test_client):
    resp = test_client.post(
        "/api/v1/benchmark/compare",
        json={"municipalities": ["3542602", "3514809"], "indicators": ["formal_employment"]},
    )
    assert resp.status_code == 200
    result = resp.json()["indicators"][0]
    assert result["status"] == "unavailable"
    assert result["values"] == {}
    assert "CAGED" in result["limitations"][0]


def test_compare_indicador_geometrico_e_incompativel(test_client):
    resp = test_client.post(
        "/api/v1/benchmark/compare",
        json={"municipalities": ["3542602", "3514809"], "indicators": ["municipality_geometries"]},
    )
    assert resp.status_code == 200
    assert resp.json()["indicators"][0]["status"] == "unavailable"
    assert resp.json()["indicators"][0]["reason"] == "non_numeric_indicator"


def test_compare_sem_periodo_comum(test_client):
    # census_population sintético: 2022 em Registro, 2010 em Eldorado — sem período comum.
    resp = test_client.post(
        "/api/v1/benchmark/compare",
        json={"municipalities": ["3542602", "3514809"], "indicators": ["census_population"]},
    )
    assert resp.status_code == 200
    result = resp.json()["indicators"][0]
    assert result["status"] == "incompatible_periods"
    assert result["ranking"] is None


def test_compare_ibge_invalido_e_normalizacao_invalida(test_client):
    resp = test_client.post(
        "/api/v1/benchmark/compare",
        json={"municipalities": ["123"], "indicators": ["population_estimate"]},
    )
    assert resp.status_code == 422
    resp = test_client.post(
        "/api/v1/benchmark/compare",
        json={
            "municipalities": ["3542602", "3514809"],
            "indicators": ["population_estimate"],
            "normalization": "log",
        },
    )
    assert resp.status_code == 422


def test_rankings_pib_per_capita(test_client):
    resp = test_client.get(
        "/api/v1/benchmark/rankings",
        params={"indicator": "municipality_gdp_per_capita", "municipalities": "3542602,3514809"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["reference_period"] == "2024"
    assert body["entries"][0]["ibge_code"] == "3514809"  # 21000 > 20000
    assert body["entries"][0]["rank"] == 1
    assert body["entries"][1]["ibge_code"] == "3542602"


def test_compare_hub_indisponivel_vira_502(unavailable_client):
    resp = unavailable_client.post(
        "/api/v1/benchmark/compare",
        json={"municipalities": ["3542602", "3514809"], "indicators": ["population_estimate"]},
    )
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "data_hub_unavailable"
