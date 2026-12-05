"""Testes de integração de Tourism Intelligence (Fase 3) — via API, fake do Hub."""


def test_overview_turismo(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/tourism/3542602/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_providers"] == 50.0
    assert body["providers_per_1000_residents"] == 0.83
    assert body["registered_providers_detail"] == 3
    assert body["source"]["source"] == "ribeira-data-hub"


def test_supply_turismo(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/tourism/3542602/supply")
    assert resp.status_code == 200
    categories = {c["indicator"]: c for c in resp.json()["categories"]}
    assert categories["registered_accommodation_providers"]["value"] == 10.0
    assert categories["registered_food_service_providers"]["value"] == 25.0


def test_demanda_sempre_indisponivel(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/tourism/3542602/demand")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "unavailable"
    assert body["observed_demand"] is None
    assert body["digital_interest"] is None
    assert body["registered_flow"] is None


def test_sazonalidade_disponivel_mensal(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/tourism/3542602/seasonality")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "available"
    assert body["peak_period"] == "2024-12"
    assert body["analysis"]["observations"] == 12


def test_perfil_visitante_indisponivel(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/tourism/3542602/visitor-profile")
    assert resp.status_code == 200
    assert resp.json()["status"] == "unavailable"


def test_hospedagem(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/tourism/3542602/accommodation")
    assert resp.status_code == 200
    body = resp.json()
    assert body["providers"] == 10.0
    assert body["share_percent"] == 20.0


def test_oportunidades_turismo(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/tourism/3542602/opportunities")
    assert resp.status_code == 200
    assert len(resp.json()["opportunities"]) == 1


def test_sustentabilidade_indisponivel(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/tourism/3542602/sustainability")
    assert resp.status_code == 200
    assert resp.json()["status"] == "unavailable"


def test_turismo_sem_dados_total_nulo(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/tourism/3514809/overview")
    assert resp.status_code == 200
    assert resp.json()["total_providers"] is None


def test_turismo_ibge_invalido(tourism_test_client):
    assert tourism_test_client.get("/api/v1/tourism/123/overview").status_code == 422


def test_turismo_hub_indisponivel(tourism_test_client, tourism_fake_client):
    tourism_fake_client.mode = "unavailable"
    resp = tourism_test_client.get("/api/v1/tourism/3542602/overview")
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "data_hub_unavailable"
