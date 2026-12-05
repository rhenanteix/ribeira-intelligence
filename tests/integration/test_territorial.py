"""Testes de integração: territorial (com cliente falso do Hub)."""



def test_list_municipalities(test_client):
    resp = test_client.get("/api/v1/territorial/municipalities")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 2
    assert body["items"][0]["ibge_code"] == "3542602"
    assert body["source"]["source"] == "ribeira-data-hub"


def test_list_municipalities_filtro_uf(test_client):
    resp = test_client.get("/api/v1/territorial/municipalities", params={"uf": "SP"})
    assert resp.status_code == 200
    assert resp.json()["count"] == 2


def test_profile_consolidado(test_client):
    resp = test_client.get("/api/v1/territorial/3542602/profile")
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "Registro"
    assert body["indicators_available"] == 2
    assert body["indicators_unavailable"] == 1
    # Indicador ausente: null + unavailable, nunca 0.
    hotel = next(i for i in body["indicators"] if i["indicator"] == "hotel_occupancy_rate")
    assert hotel["value"] is None
    assert hotel["status"] == "unavailable"


def test_profile_municipio_inexistente_404(test_client):
    resp = test_client.get("/api/v1/territorial/9999999/profile")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "data_hub_not_found"


def test_profile_ibge_invalido_422(test_client):
    for invalido in ("123", "abcdefg", "35426022"):
        resp = test_client.get(f"/api/v1/territorial/{invalido}/profile")
        assert resp.status_code == 422, invalido
        assert resp.json()["error"]["code"] == "invalid_ibge_code"


def test_indicators(test_client):
    resp = test_client.get("/api/v1/territorial/3542602/indicators")
    assert resp.status_code == 200
    assert resp.json()["count"] == 3


def test_history_com_serie(test_client):
    resp = test_client.get(
        "/api/v1/territorial/3542602/history", params={"indicator": "population"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 3
    assert body["status"] == "available"
    assert body["points"][0] == {"period": "2022", "value": 58000}


def test_history_vazia_nao_e_erro(test_client):
    resp = test_client.get(
        "/api/v1/territorial/3542602/history", params={"indicator": "empty_indicator"}
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "empty"
    assert resp.json()["count"] == 0


def test_hub_indisponivel_vira_502(test_client, fake_client):
    fake_client.mode = "unavailable"
    resp = test_client.get("/api/v1/territorial/3542602/profile")
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "data_hub_unavailable"


def test_request_id_presente(test_client):
    resp = test_client.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID")
