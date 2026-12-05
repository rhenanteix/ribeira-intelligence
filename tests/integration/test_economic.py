"""Testes de integração da Economic Intelligence (Fase 2, dados sintéticos)."""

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


def test_overview_registro_setores_e_hhi(economic_client):
    resp = economic_client.get("/api/v1/economic/3542602/overview")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["gdp"] == 1_210_000_000.0
    assert body["gdp_per_capita"] == 20000.0
    assert body["population"] == 60000.0
    shares = {s["sector"]: s["share_percent"] for s in body["sector_shares"]}
    assert shares["Serviços"] == 50.0
    assert shares["Indústria"] == 25.0
    assert shares["Agropecuária"] == pytest.approx(16.67, abs=0.01)
    # HHI = 50² + 25² + 16,67² + 8,33² ≈ 3472,28 => alta concentração.
    assert body["hhi"] == pytest.approx(3472.28, abs=0.01)
    assert body["hhi_interpretation"] == "alta concentração setorial"
    assert any("nominais" in limit for limit in body["limitations"])
    assert any("Quociente locacional" in limit for limit in body["limitations"])


def test_employment_e_businesses_indisponiveis_com_fontes(economic_client):
    resp = economic_client.get("/api/v1/economic/3542602/employment")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "unavailable"
    assert body["indicators"] == []
    codes = [item["code"] for item in body["unavailable"]]
    assert "formal_employment" in codes and "admissions" in codes
    assert "CAGED" in body["unavailable"][0]["required_sources"]

    resp = economic_client.get("/api/v1/economic/3542602/businesses")
    assert resp.status_code == 200
    codes = [item["code"] for item in resp.json()["unavailable"]]
    assert "number_of_businesses" in codes and "cnae_distribution" in codes


def test_sectors_reaproveita_overview(economic_client):
    resp = economic_client.get("/api/v1/economic/3542602/sectors")
    assert resp.status_code == 200
    assert resp.json()["hhi"] == pytest.approx(3472.28, abs=0.01)


def test_trends_cagr_e_correlacao_sem_causalidade(economic_client):
    resp = economic_client.get("/api/v1/economic/3542602/trends")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    analyses = {a["indicator"]: a for a in body["analyses"]}
    assert analyses["municipality_gdp"]["cagr"] == pytest.approx(0.10)
    assert analyses["municipality_gdp"]["observations"] == 3
    assert analyses["municipality_gdp"]["trend"]["direction"] == "crescente"
    corr = body["correlation_gdp_population"]
    assert corr is not None
    assert corr["pearson"] == pytest.approx(1.0, abs=0.01)
    assert "não implica causalidade" in corr["warning"].lower() or "causalidade" in corr["warning"]


def test_opportunities_hipoteses_com_evidencias(economic_client):
    resp = economic_client.get("/api/v1/economic/3542602/opportunities")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["opportunities"], "HHI alto deveria gerar hipótese de diversificação"
    opp = body["opportunities"][0]
    assert opp["id"] == "diversificacao-setorial"
    assert opp["priority"] in ("low", "medium")
    assert opp["evidence"]
    assert opp["limitations"]
    assert "investimento" not in opp["description"].lower() or "não" in opp["description"].lower()


def test_opportunities_eldorado_agropecuaria(economic_client):
    resp = economic_client.get("/api/v1/economic/3514809/opportunities")
    assert resp.status_code == 200
    ids = [o["id"] for o in resp.json()["opportunities"]]
    assert "valor-agropecuaria" in ids  # agropecuária = 42,86% do VAB


def test_economic_ibge_invalido(economic_client):
    assert economic_client.get("/api/v1/economic/123/overview").status_code == 422
