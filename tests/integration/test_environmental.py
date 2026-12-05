"""Testes de integração de Environmental Intelligence (Fase 5) — via API, fake do Hub."""



def test_overview_ambiental_parcial(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/environmental/3542602/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "partial"
    assert body["area_km2"] == 722.0
    assert body["centroid"]["coordinates"] == [-47.9, -24.55]
    assert body["bbox"] is not None
    assert len(body["neighbors"]) == 2
    assert body["spatial_indicators"] == []
    assert len(body["unavailable"]) == 8
    assert any(s.startswith("MapBiomas") for s in body["priority_sources"])


def test_overview_ambiental_sem_geometria(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/environmental/3514809/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "partial"
    assert body["area_km2"] is None
    assert body["neighbors"] == []
    assert any("Geometria municipal" in item for item in body["limitations"])


def test_secoes_ambientais_indisponiveis(tourism_test_client):
    land = tourism_test_client.get("/api/v1/environmental/3542602/land-use")
    assert land.status_code == 200
    assert land.json()["status"] == "unavailable"
    assert {u["code"] for u in land.json()["unavailable"]} == {"vegetation_cover", "land_use"}

    protected = tourism_test_client.get("/api/v1/environmental/3542602/protected-areas")
    assert protected.json()["unavailable"][0]["code"] == "protected_areas"

    water = tourism_test_client.get("/api/v1/environmental/3542602/water")
    assert {u["code"] for u in water.json()["unavailable"]} == {"water_resources", "sanitation_coverage"}

    sust = tourism_test_client.get("/api/v1/environmental/3542602/sustainability")
    assert sust.json()["status"] == "unavailable"
    assert "territorial_sustainability" in [u["code"] for u in sust.json()["unavailable"]]


def test_ambiental_ibge_invalido(tourism_test_client):
    for suffix in ("overview", "land-use", "protected-areas", "water", "sustainability"):
        assert tourism_test_client.get(f"/api/v1/environmental/123/{suffix}").status_code == 422


def test_ambiental_hub_fora_tolerado(tourism_test_client, tourism_fake_client):
    # O overview ambiental tolera a falha do Hub (geometria -> null), não dá 502.
    tourism_fake_client.mode = "unavailable"
    resp = tourism_test_client.get("/api/v1/environmental/3542602/overview")
    assert resp.status_code == 200
    assert resp.json()["status"] == "partial"
    assert resp.json()["area_km2"] is None
