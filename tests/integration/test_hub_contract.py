"""Teste de contrato: o DataHubClient consome um stub do Hub via HTTP real.

O stub implementa os endpoints VERIFICADOS do Hub (municípios/indicadores e
histórico de indicador) e é servido via ASGITransport — prova que o cliente
fala o contrato real, não só um mock em memória.
"""

import httpx
import pytest
from fastapi import FastAPI

from ribeira_intelligence.clients.data_hub.client import DataHubClient
from ribeira_intelligence.modules.benchmarking.service import compare


def _build_stub_hub() -> FastAPI:
    stub = FastAPI()

    @stub.get("/health/live")
    async def _live():
        return {"status": "ok"}

    @stub.get("/api/v1/municipalities")
    async def _list_municipalities(uf: str | None = None, name: str | None = None):
        items = [
            {"code": "3542602", "name": "Registro", "uf": "SP", "level": "municipality"},
            {"code": "3514809", "name": "Eldorado", "uf": "SP", "level": "municipality"},
        ]
        if uf:
            items = [m for m in items if m["uf"] == uf]
        return items

    @stub.get("/api/v1/municipalities/compare")
    async def _compare(municipalities: str, indicators: str | None = None, period: str | None = None):
        return {"municipalities": municipalities.split(","), "indicators": indicators, "period": period}

    @stub.get("/api/v1/municipalities/compare/metadata")
    async def _compare_metadata(municipalities: str):
        return {"municipalities": municipalities.split(",")}

    @stub.get("/api/v1/municipalities/{code}")
    async def _municipality(code: str):
        return {"code": code, "name": "Registro", "uf": "SP", "level": "municipality"}

    @stub.get("/api/v1/municipalities/{code}/summary")
    async def _municipality_summary(code: str):
        return {"territory_code": code, "observations": []}

    @stub.get("/api/v1/municipalities/{code}/economy/summary")
    async def _economy_summary(code: str):
        return {"territory_code": code, "gdp": []}

    @stub.get("/api/v1/municipalities/{code}/demography/summary")
    async def _demography_summary(code: str):
        return {"territory_code": code, "demography": []}

    @stub.get("/api/v1/municipalities/{code}/derived-indicators")
    async def _derived(code: str):
        return {"territory_code": code, "derived_indicators": []}

    @stub.get("/api/v1/indicators")
    async def _list_indicators():
        return [{"code": "municipality_gdp", "unit": "BRL", "frequency": "annual"}]

    @stub.get("/api/v1/indicators/{code}/observations")
    async def _observations(code: str):
        return [{"indicator_code": code, "reference_period": "2024", "value": 1_210_000_000}]

    @stub.get("/api/v1/indicators/{code}/metadata")
    async def _indicator_metadata(code: str):
        return {"code": code, "unit": "BRL", "frequency": "annual"}

    @stub.get("/api/v1/geo/municipalities/{code}/geometry")
    async def _geometry(code: str, simplified: bool = False):
        return {
            "territory_code": code,
            "geometry": {"type": "Polygon", "coordinates": [[[-48.0, -24.5], [-47.9, -24.5], [-47.9, -24.6], [-48.0, -24.6], [-48.0, -24.5]]]},
            "centroid": {"type": "Point", "coordinates": [-47.95, -24.55]},
            "area_km2": 1000,
        }

    @stub.get("/api/v1/geo/municipalities/{code}/neighbors")
    async def _neighbors(code: str):
        return [{"code": "3514809", "name": "Eldorado"}]

    @stub.get("/api/v1/geo/municipalities/{code}/spatial-indicators")
    async def _spatial(code: str, indicator: str | None = None, period: str | None = None):
        return []

    @stub.get("/api/v1/municipalities/{code}/indicators")
    async def _indicators(code: str):
        return [
            {"indicator": "municipality_gdp", "value": 1_210_000_000, "unit": "BRL", "reference_period": "2024"},
            {"indicator": "population_estimate", "value": 60000, "unit": "persons", "reference_period": "2024"},
        ]

    @stub.get("/api/v1/indicators/{code}/history")
    async def _history(code: str, territory: str | None = None, limit: int = 100):
        series = {
            ("municipality_gdp", "3542602"): [("2022", 1_000_000_000), ("2023", 1_100_000_000), ("2024", 1_210_000_000)],
            ("municipality_gdp", "3514809"): [("2022", 300_000_000), ("2023", 330_000_000), ("2024", 363_000_000)],
        }
        points = series.get((code, territory), [])
        return [{"period": p, "value": v} for p, v in points[:limit]]

    @stub.get("/api/v1/municipalities/{code}/tourism/summary")
    async def _tourism_summary(code: str):
        return {
            "territory_code": code,
            "providers": [
                {"municipality_code": code, "name": "Hotel Stub", "category": "accommodation"},
                {"municipality_code": code, "name": "Restaurante Stub", "category": "food_service"},
            ],
        }

    @stub.get("/api/v1/municipalities/{code}/tourism-profile")
    async def _tourism_profile(code: str):
        return {"territory_code": code, "providers": [], "derived_indicators": []}

    return stub


@pytest.mark.asyncio
async def test_cliente_consume_stub_do_hub_via_http():
    transport = httpx.ASGITransport(app=_build_stub_hub())
    async with DataHubClient(base_url="http://stub-hub", transport=transport) as client:
        result = await compare(
            client,
            municipalities=["3542602", "3514809"],
            indicators=["municipality_gdp"],
        )
    assert len(result.indicators) == 1
    item = result.indicators[0]
    assert item.reference_period == "2024"
    assert item.values == {"3542602": 1_210_000_000.0, "3514809": 363_000_000.0}
    assert item.ranking == ["3542602", "3514809"]
    assert item.status == "available"


@pytest.mark.asyncio
async def test_cliente_cobre_todos_os_metodos_do_contrato():
    """Fase 8: cada método do DataHubClient fala com o stub via HTTP real.

    Cobre health, municípios (lista/detalhe/indicadores/compare/metadata),
    resumos (summary/economy/demography/derived/tourism), indicadores
    (lista/observações/histórico/metadata) e geo (geometria/vizinhos/
    indicadores espaciais). Se o Hub real mudar um path, este teste falha
    antes de qualquer endpoint de negócio.
    """
    transport = httpx.ASGITransport(app=_build_stub_hub())
    async with DataHubClient(base_url="http://stub-hub", transport=transport) as client:
        assert (await client.health_check())["reachable"] is True
        assert len(await client.list_municipalities(uf="SP")) == 2
        assert (await client.get_municipality("3542602"))["name"] == "Registro"
        assert len(await client.get_municipality_indicators("3542602")) == 2
        compared = await client.compare_municipalities(["3542602", "3514809"], indicators=["municipality_gdp"])
        assert compared["municipalities"] == ["3542602", "3514809"]
        assert (await client.get_compare_metadata(["3542602"]))["municipalities"] == ["3542602"]
        assert (await client.get_municipality_summary("3542602"))["territory_code"] == "3542602"
        assert (await client.get_economy_summary("3542602"))["territory_code"] == "3542602"
        assert (await client.get_demography_summary("3542602"))["territory_code"] == "3542602"
        assert (await client.get_derived_indicators("3542602"))["derived_indicators"] == []
        assert (await client.list_indicators())[0]["code"] == "municipality_gdp"
        assert (await client.get_indicator_observations("municipality_gdp"))[0]["value"] == 1_210_000_000
        assert (await client.get_indicator_metadata("municipality_gdp"))["unit"] == "BRL"
        history = await client.get_indicator_history("municipality_gdp", territory="3542602")
        assert [p["period"] for p in history] == ["2022", "2023", "2024"]
        geometry = await client.get_municipality_geometry("3542602")
        assert geometry["geometry"]["type"] == "Polygon"
        assert geometry["centroid"]["coordinates"] == [-47.95, -24.55]
        assert (await client.get_municipality_neighbors("3542602"))[0]["code"] == "3514809"
        assert await client.get_spatial_indicators("3542602") == []


@pytest.mark.asyncio
async def test_cliente_consume_resumo_turistico_do_hub_via_http():
    """Contrato Fase 3: /tourism/summary e /tourism-profile (router summary do Hub)."""
    from ribeira_intelligence.modules.tourism.service import get_overview

    transport = httpx.ASGITransport(app=_build_stub_hub())
    async with DataHubClient(base_url="http://stub-hub", transport=transport) as client:
        summary = await client.get_tourism_summary("3542602")
        assert len(summary["providers"]) == 2
        profile = await client.get_tourism_profile("3542602")
        assert profile["territory_code"] == "3542602"
        # O overview usa os dois: indicadores (stub só tem PIB/população) + detalhe.
        result = await get_overview(client, "3542602")
    assert result.registered_providers_detail == 2
    assert result.total_providers is None  # stub não tem Cadastur: null, nunca 0
