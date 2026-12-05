"""Testes unitários de Environmental Intelligence (Fase 5) — serviço, sem HTTP.

Dados SINTÉTICOS (fixtures). O ponto central: geometria/área/vizinhos são
contexto territorial real do Hub; nenhum diagnóstico ambiental é produzido
sem indicadores — e área não é uso do solo.
"""

import pytest

from ribeira_intelligence.modules.environmental import service
from tests.conftest import FakeDataHubClient, TourismFakeDataHubClient


@pytest.fixture
def client():
    return TourismFakeDataHubClient()


async def test_overview_ambiental_parcial_com_geometria_real(client):
    resp = await service.get_overview(client, "3542602")
    assert resp.status == "partial"
    assert resp.area_km2 == 722.0
    assert resp.centroid == {"type": "Point", "coordinates": [-47.9, -24.55]}
    assert resp.bbox is not None
    assert len(resp.neighbors) == 2
    assert resp.neighbors[0]["neighbor_code"] == "3514809"
    assert resp.spatial_indicators == []  # gold.spatial_indicators vazia no fixture
    codes = [u.code for u in resp.unavailable]
    assert codes == [
        "vegetation_cover",
        "land_use",
        "protected_areas",
        "water_resources",
        "sanitation_coverage",
        "solid_waste",
        "climate_indicators",
        "territorial_sustainability",
    ]
    assert any(s.startswith("MapBiomas") for s in resp.priority_sources)
    assert any("não é diagnóstico ambiental" in item.lower() or "não sustentam" in item for item in resp.limitations)


async def test_overview_ambiental_sem_geometria():
    # Fake sem geometria (município diferente de 3542602 -> 404 no fake).
    client = TourismFakeDataHubClient()
    resp = await service.get_overview(client, "3514809")
    assert resp.status == "partial"
    assert resp.area_km2 is None
    assert resp.centroid is None
    assert resp.neighbors == []
    assert any("Geometria municipal" in item for item in resp.limitations)


async def test_overview_ambiental_hub_fora():
    client = FakeDataHubClient(mode="unavailable")
    # Geometria/vizinhos/indicadores falham de forma tolerada: overview não dá 502.
    resp = await service.get_overview(client, "3542602")
    assert resp.status == "partial"
    assert resp.area_km2 is None
    assert resp.neighbors == []
    assert any("Geometria municipal" in item for item in resp.limitations)


async def test_land_use_nao_confunde_area_com_uso_do_solo(client):
    resp = await service.get_land_use(client, "3542602")
    assert resp.status == "unavailable"
    assert {u.code for u in resp.unavailable} == {"vegetation_cover", "land_use"}
    assert any("não é uso do solo" in item for item in resp.limitations)


async def test_areas_protegidas_agua_e_sustentabilidade_indisponiveis(client):
    protected = await service.get_protected_areas(client, "3542602")
    assert protected.status == "unavailable"
    assert [u.code for u in protected.unavailable] == ["protected_areas"]
    water = await service.get_water(client, "3542602")
    assert water.status == "unavailable"
    assert {u.code for u in water.unavailable} == {"water_resources", "sanitation_coverage"}
    sust = await service.get_sustainability(client, "3542602")
    assert sust.status == "unavailable"
    assert "territorial_sustainability" in [u.code for u in sust.unavailable]
    assert any("Ribeira Sustain" in item for item in sust.limitations)


async def test_ambiental_ibge_invalido(client):
    with pytest.raises(Exception):
        await service.get_overview(client, "123")
