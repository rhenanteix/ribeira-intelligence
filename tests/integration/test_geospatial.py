"""Testes de integração do Geo Intelligence (Fase 6).

End-to-end via HTTP: boundaries (GeoJSON válido), pontos de interesse,
densidade, serviços, heatmap e cobertura. Dados SINTÉTICOS (fixtures).
"""

import pytest
from fastapi.testclient import TestClient

from ribeira_intelligence.core.dependencies import get_data_hub_client
from ribeira_intelligence.main import create_app
from tests.conftest import FakeDataHubClient, ScoringFakeDataHubClient, TourismFakeDataHubClient


@pytest.fixture
def geo_client():
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: ScoringFakeDataHubClient()
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def base_geo_client():
    """Cliente com geometria só para Registro (fake base) — cobre o caminho sem dados."""
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: FakeDataHubClient()
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def tourism_geo_client():
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: TourismFakeDataHubClient()
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_boundaries_geojson_valido(geo_client):
    resp = geo_client.get("/api/v1/geo/3542602/boundaries")
    assert resp.status_code == 200
    body = resp.json()
    assert body["crs"] == "EPSG:4326"
    assert body["area_km2"] is not None and body["area_km2"] > 0
    geojson = body["geojson"]
    assert geojson["type"] == "FeatureCollection"
    assert geojson["crs"] == "EPSG:4326"
    assert len(geojson["features"]) == 1
    feature = geojson["features"][0]
    assert feature["type"] == "Feature"
    assert feature["geometry"]["type"] == "Polygon"
    assert feature["properties"]["territory_code"] == "3542602"
    # Todas as coordenadas em longitude/latitude válidos.
    for ring in feature["geometry"]["coordinates"]:
        for lon, lat in ring:
            assert -180.0 <= lon <= 180.0
            assert -90.0 <= lat <= 90.0


def test_boundaries_sem_geometria_502(base_geo_client):
    # Eldorado não tem geometria no fake base: indisponível, sem inventar.
    resp = base_geo_client.get("/api/v1/geo/3514809/boundaries")
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "geometry_unavailable"


def test_boundaries_ibge_invalido_422(geo_client):
    assert geo_client.get("/api/v1/geo/123/boundaries").status_code == 422


def test_points_of_interest_sem_coordenadas(tourism_geo_client):
    # silver.tourism_providers não tem latitude/longitude no Hub: os 3
    # prestadores sintéticos vêm sem coordenadas, nunca com ponto inventado.
    resp = tourism_geo_client.get("/api/v1/geo/3542602/points-of-interest")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["points"]) == 3
    assert body["georeferenced_count"] == 0
    assert body["providers_without_coordinates"] == 3
    assert body["geojson"]["features"] == []
    assert all(p["latitude"] is None and p["longitude"] is None for p in body["points"])
    assert body["unavailable"][0]["code"] == "poi_coordinates"


def test_points_of_interest_sem_prestadores(tourism_geo_client):
    resp = tourism_geo_client.get("/api/v1/geo/3514809/points-of-interest")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "unavailable"
    assert body["points"] == []


def test_density_populacao_sobre_area(geo_client):
    resp = geo_client.get("/api/v1/geo/3542602/density")
    assert resp.status_code == 200
    body = resp.json()
    assert body["area_km2"] is not None and body["area_km2"] > 0
    assert body["population"] is not None
    assert body["density_per_km2"] == pytest.approx(body["population"] / body["area_km2"], abs=0.01)
    assert body["providers_per_km2"] is not None


def test_services_por_km2(tourism_geo_client):
    resp = tourism_geo_client.get("/api/v1/geo/3542602/services")
    assert resp.status_code == 200
    body = resp.json()
    assert body["area_km2"] == 722.0
    assert body["total_providers"] == 50
    for category in body["categories"]:
        assert category["per_km2"] is not None
        assert category["per_km2"] == pytest.approx(category["value"] / 722.0, abs=0.0001)


def test_heatmap_pontos_com_centroide_e_peso(geo_client):
    resp = geo_client.get("/api/v1/geo/3542602/heatmap")
    assert resp.status_code == 200
    body = resp.json()
    assert body["weight_metric"] == "providers_per_1000"
    assert body["municipalities_with_data"] == 22
    assert body["municipalities_without_data"] == []
    for point in body["points"]:
        assert point["centroid"] is not None
        assert -180.0 <= point["centroid"]["longitude"] <= 180.0
        assert -90.0 <= point["centroid"]["latitude"] <= 90.0
        assert point["weight"] is not None and point["weight"] > 0


def test_heatmap_peso_densidade_e_peso_invalido(geo_client):
    resp = geo_client.get("/api/v1/geo/3542602/heatmap?weight=population_density")
    assert resp.status_code == 200
    assert resp.json()["weight_metric"] == "population_density"
    assert resp.json()["municipalities_with_data"] == 22
    resp = geo_client.get("/api/v1/geo/3542602/heatmap?weight=peso_inexistente")
    assert resp.status_code == 422


def test_heatmap_sem_centroides_lista_vazia(base_geo_client):
    # Fake base: só Registro tem geometria, mas sem indicadores de turismo
    # (indicador "population", não "population_estimate") — nenhum ponto.
    resp = base_geo_client.get("/api/v1/geo/3542602/heatmap")
    assert resp.status_code == 200
    body = resp.json()
    assert body["points"] == []
    assert body["municipalities_with_data"] == 0
    assert len(body["municipalities_without_data"]) == 22


def test_coverage_regiao_toda_com_geometria(geo_client):
    resp = geo_client.get("/api/v1/geo/3542602/coverage")
    assert resp.status_code == 200
    body = resp.json()
    assert body["municipalities_total"] == 22
    assert body["municipalities_with_geometry"] == 22
    assert body["coverage"] == 1.0
    assert len(body["entries"]) == 22
    assert all(e["has_geometry"] for e in body["entries"])


def test_coverage_so_registro_com_geometria(base_geo_client):
    resp = base_geo_client.get("/api/v1/geo/3542602/coverage")
    assert resp.status_code == 200
    body = resp.json()
    assert body["municipalities_total"] == 22
    assert body["municipalities_with_geometry"] == 1
    assert body["coverage"] == pytest.approx(1 / 22, abs=0.0001)
    assert sum(1 for e in body["entries"] if e["has_geometry"]) == 1
