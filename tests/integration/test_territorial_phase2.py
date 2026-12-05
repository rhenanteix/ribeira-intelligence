"""Testes do aprofundamento territorial da Fase 2 (diagnóstico e região)."""

import pytest
from fastapi.testclient import TestClient

from ribeira_intelligence.core.dependencies import get_data_hub_client
from ribeira_intelligence.main import create_app
from tests.conftest import EconomicFakeDataHubClient


@pytest.fixture
def economic_client():
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: EconomicFakeDataHubClient()
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_diagnosis_registro(economic_client):
    resp = economic_client.get("/api/v1/territorial/3542602/diagnosis")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Registro"
    pop = body["population_evolution"]
    assert pop["observations"] == 3
    assert pop["cagr"] == pytest.approx(0.0171, abs=0.001)
    assert pop["trend"]["direction"] == "crescente"
    gdp = body["gdp_evolution"]
    assert gdp["cagr"] == pytest.approx(0.10)
    assert body["density"] == 100.0  # 60000 habitantes / 600 km²
    assert body["economy_snapshot"]["hhi"] == pytest.approx(3472.28, abs=0.01)
    gap_codes = [g["code"] for g in body["gaps"]]
    assert "formal_employment" in gap_codes
    assert "age_distribution" in gap_codes
    assert any("Distribuição etária" in limit for limit in body["limitations"])


def test_region_overview_vale_do_ribeira(test_client):
    resp = test_client.get("/api/v1/territorial/regions/vale-do-ribeira/overview")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["region_id"] == "vale-do-ribeira"
    assert len(body["municipalities"]) == 22
    assert body["municipalities_with_data"] == 22
    assert len(body["indicators"]) == 3
    pop = next(i for i in body["indicators"] if i["indicator"] == "population_estimate")
    assert pop["values"]["3542602"] == 60000.0
    # Dados sintéticos: os demais municípios caem no fallback da fixture (60000),
    # então o ranking empata — o que importa é conter os 22 códigos.
    assert set(pop["ranking"]) == set(body["municipalities"])
    assert "lista explícita" in body["methodology"]


def test_region_desconhecida_404(test_client):
    resp = test_client.get("/api/v1/territorial/regions/inexistente/overview")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "region_not_found"
