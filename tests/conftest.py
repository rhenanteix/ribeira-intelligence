"""Fixtures de teste: cliente falso do Data Hub + app FastAPI com overrides."""

import copy

import pytest
from fastapi.testclient import TestClient

from ribeira_intelligence.core.dependencies import get_data_hub_client
from ribeira_intelligence.core.exceptions import DataHubNotFound, DataHubUnavailable
from ribeira_intelligence.main import create_app
from tests.fixtures.synthetic_hub import (
    SYNTHETIC_CATALOG,
    SYNTHETIC_ECONOMIC_INDICATORS,
    SYNTHETIC_GEOMETRY,
    SYNTHETIC_HISTORY,
    SYNTHETIC_HISTORY_BY_KEY,
    SYNTHETIC_INDICATORS,
    SYNTHETIC_MUNICIPALITIES,
    SYNTHETIC_NEIGHBORS,
    SYNTHETIC_TOURISM_INDICATORS,
    SYNTHETIC_TOURISM_PROVIDERS,
)


class FakeDataHubClient:
    """Imita o DataHubClient com dados sintéticos (ver tests/fixtures/)."""

    def __init__(self, mode: str = "ok"):
        self.mode = mode  # ok | unavailable | not_found
        self.calls: list[str] = []

    def _guard(self, name: str):
        self.calls.append(name)
        if self.mode == "unavailable":
            raise DataHubUnavailable("Hub sintético indisponível (teste)")
        if self.mode == "not_found":
            raise DataHubNotFound("Recurso sintético inexistente (teste)")

    async def health_check(self):
        self._guard("health_check")
        return {"reachable": True, "status": "ok", "latency_ms": 1.2}

    async def list_municipalities(self, uf=None, name=None):
        self._guard("list_municipalities")
        items = SYNTHETIC_MUNICIPALITIES
        if uf:
            items = [m for m in items if m.get("uf") == uf]
        return {"items": items}

    async def get_municipality(self, ibge_code):
        self._guard("get_municipality")
        for item in SYNTHETIC_MUNICIPALITIES:
            if item["ibge_code"] == ibge_code:
                return item
        raise DataHubNotFound(f"Município {ibge_code} não encontrado (teste)")

    async def get_municipality_indicators(self, ibge_code, indicator=None, period=None):
        self._guard("get_municipality_indicators")
        if ibge_code != "3542602":
            return []
        return SYNTHETIC_INDICATORS

    async def compare_municipalities(self, codes, indicators=None, period=None, period_policy="latest_common"):
        self._guard("compare_municipalities")
        return {"municipalities": codes}

    async def list_indicators(self):
        self._guard("list_indicators")
        return SYNTHETIC_CATALOG

    async def get_indicator_observations(self, indicator_code):
        self._guard("get_indicator_observations")
        return []

    async def get_indicator_history(self, indicator_code, territory=None, limit=100):
        self._guard("get_indicator_history")
        if indicator_code == "empty_indicator":
            return []
        keyed = SYNTHETIC_HISTORY_BY_KEY.get((indicator_code, territory))
        if keyed is not None:
            return keyed
        return SYNTHETIC_HISTORY

    async def get_indicator_metadata(self, indicator_code):
        self._guard("get_indicator_metadata")
        return {"code": indicator_code, "source": "ibge"}

    async def get_municipality_summary(self, ibge_code):
        self._guard("get_municipality_summary")
        return {"territory_code": ibge_code, "observations": []}

    async def get_tourism_summary(self, ibge_code):
        self._guard("get_tourism_summary")
        if ibge_code == "3542602":
            return {"territory_code": ibge_code, "providers": SYNTHETIC_TOURISM_PROVIDERS}
        return {"territory_code": ibge_code, "providers": []}

    async def get_tourism_profile(self, ibge_code):
        self._guard("get_tourism_profile")
        providers = SYNTHETIC_TOURISM_PROVIDERS if ibge_code == "3542602" else []
        return {"territory_code": ibge_code, "providers": providers, "derived_indicators": []}

    async def get_economy_summary(self, ibge_code):
        self._guard("get_economy_summary")
        return {"territory_code": ibge_code, "gdp": []}

    async def get_demography_summary(self, ibge_code):
        self._guard("get_demography_summary")
        return {"territory_code": ibge_code, "demography": []}

    async def get_derived_indicators(self, ibge_code):
        self._guard("get_derived_indicators")
        return {"territory_code": ibge_code, "derived_indicators": []}

    async def get_compare_metadata(self, codes):
        self._guard("get_compare_metadata")
        return {"municipalities": codes}

    async def get_municipality_geometry(self, ibge_code, simplified=False):
        self._guard("get_municipality_geometry")
        if ibge_code != "3542602":
            raise DataHubNotFound(f"Geometria de {ibge_code} não encontrada (teste)")
        return SYNTHETIC_GEOMETRY

    async def get_municipality_neighbors(self, ibge_code):
        self._guard("get_municipality_neighbors")
        return SYNTHETIC_NEIGHBORS if ibge_code == "3542602" else []

    async def get_spatial_indicators(self, ibge_code, indicator=None, period=None):
        self._guard("get_spatial_indicators")
        return []  # gold.spatial_indicators vazia no fixture sintético


class EconomicFakeDataHubClient(FakeDataHubClient):
    """Fake com indicadores econômicos completos (VAB setorial) — testes da Fase 2."""

    async def get_municipality_indicators(self, ibge_code, indicator=None, period=None):
        self._guard("get_municipality_indicators")
        items = SYNTHETIC_ECONOMIC_INDICATORS.get(ibge_code, [])
        if indicator:
            items = [i for i in items if i["indicator"] == indicator]
        return items


class TourismFakeDataHubClient(EconomicFakeDataHubClient):
    """Fake com indicadores econômicos + Cadastur — testes da Fase 3."""

    async def get_municipality_indicators(self, ibge_code, indicator=None, period=None):
        self._guard("get_municipality_indicators")
        items = list(SYNTHETIC_ECONOMIC_INDICATORS.get(ibge_code, []))
        if ibge_code == "3542602":
            items = items + SYNTHETIC_TOURISM_INDICATORS
        if indicator:
            items = [i for i in items if i["indicator"] == indicator]
        return items


class ScoringFakeDataHubClient(TourismFakeDataHubClient):
    """Fake com indicadores determinísticos para TODOS os municípios da região
    (Fase 6) — valores sintéticos derivados do código IBGE, só para testar
    normalização min-max e geometria. Geometria sintética para todos os códigos.
    """

    def _scoring_indicators(self, ibge_code):
        n = int(ibge_code)
        population = 10000 + (n % 100) * 1000
        gdp_per_capita = 15000 + (n % 17) * 1000
        gdp = population * gdp_per_capita
        agri_share = 0.10 + (n % 5) * 0.04
        industry_share, services_share = 0.20, 0.50
        public_share = 1.0 - agri_share - industry_share - services_share
        total_gva = gdp * 0.9
        area = 500 + (n % 50)
        return [
            {"indicator": "population_estimate", "value": population, "unit": "persons", "reference_period": "2024", "source": "ibge"},
            {"indicator": "municipality_gdp", "value": gdp, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
            {"indicator": "municipality_gdp_per_capita", "value": gdp_per_capita, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
            {"indicator": "agriculture_gva", "value": total_gva * agri_share, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
            {"indicator": "industry_gva", "value": total_gva * industry_share, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
            {"indicator": "services_gva", "value": total_gva * services_share, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
            {"indicator": "public_administration_gva", "value": total_gva * public_share, "unit": "BRL", "reference_period": "2024", "source": "ibge"},
            {"indicator": "census_territorial_area", "value": area, "unit": "km2", "reference_period": "2022", "source": "ibge"},
            {"indicator": "population_density", "value": round(population / area, 2), "unit": "persons/km2", "reference_period": "2022", "source": "ibge"},
            {"indicator": "registered_tourism_providers", "value": 5 + (n % 7), "unit": "providers", "reference_period": "2024-12", "source": "mtur"},
            {"indicator": "registered_accommodation_providers", "value": 2 + (n % 3), "unit": "providers", "reference_period": "2024-12", "source": "mtur"},
            {"indicator": "registered_food_service_providers", "value": 3 + (n % 4), "unit": "providers", "reference_period": "2024-12", "source": "mtur"},
            {"indicator": "registered_travel_agencies", "value": 1 + (n % 2), "unit": "providers", "reference_period": "2024-12", "source": "mtur"},
        ]

    async def get_municipality_indicators(self, ibge_code, indicator=None, period=None):
        self._guard("get_municipality_indicators")
        items = self._scoring_indicators(ibge_code)
        if indicator:
            items = [i for i in items if i["indicator"] == indicator]
        return items

    async def get_municipality_geometry(self, ibge_code, simplified=False):
        self._guard("get_municipality_geometry")
        n = int(ibge_code)
        geometry = copy.deepcopy(SYNTHETIC_GEOMETRY)
        geometry["territory_code"] = ibge_code
        geometry["territory_name"] = f"Município {ibge_code}"
        lon = -48.0 + (n % 10) * 0.01
        lat = -24.5 - (n % 10) * 0.01
        geometry["centroid"] = {"type": "Point", "coordinates": [lon, lat]}
        geometry["area_km2"] = 500 + (n % 50)
        return geometry


@pytest.fixture
def fake_client():
    return FakeDataHubClient()


@pytest.fixture
def tourism_fake_client():
    return TourismFakeDataHubClient()


@pytest.fixture
def test_client(fake_client):
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: fake_client
    # Evita rate-limit entre testes e cliente real no lifespan.
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def tourism_test_client(tourism_fake_client):
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: tourism_fake_client
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
