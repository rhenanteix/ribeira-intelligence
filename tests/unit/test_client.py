"""Testes do DataHubClient: retry, timeout, rate limit, cache, circuit-breaker, erros."""

import httpx
import pytest

from ribeira_intelligence.clients.data_hub.client import DataHubClient
from ribeira_intelligence.core.exceptions import (
    DataHubError,
    DataHubNotFound,
    DataHubRateLimited,
    DataHubUnavailable,
)


def _client(handler, **kwargs):
    kwargs.setdefault("max_retries", 2)
    kwargs.setdefault("cache_ttl_seconds", 300)
    return DataHubClient(
        base_url="http://hub.test", transport=httpx.MockTransport(handler), **kwargs
    )


async def test_success_and_cache():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, json={"items": [{"ibge_code": "3542602"}]})

    async with _client(handler) as client:
        first = await client.list_municipalities()
        second = await client.list_municipalities()
    assert first == second
    assert calls["n"] == 1  # segunda chamada veio do cache


async def test_retry_on_500_then_success():
    attempts = {"n": 0}

    def handler(request):
        attempts["n"] += 1
        if attempts["n"] < 3:
            return httpx.Response(500, json={"detail": "erro"})
        return httpx.Response(200, json={"status": "ok"})

    async with _client(handler, max_retries=2) as client:
        result = await client.health_check()
    assert result["reachable"] is True
    assert attempts["n"] == 3


async def test_429_respects_retry_after_then_succeeds():
    attempts = {"n": 0}

    def handler(request):
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={})
        return httpx.Response(200, json={"status": "ok"})

    async with _client(handler, max_retries=2) as client:
        result = await client.health_check()
    assert result["reachable"] is True
    assert attempts["n"] == 2


async def test_429_exhausted_raises_rate_limited():
    def handler(request):
        return httpx.Response(429, headers={"Retry-After": "0"}, json={})

    async with _client(handler, max_retries=1) as client:
        with pytest.raises(DataHubRateLimited):
            await client.health_check()


async def test_404_maps_to_not_found():
    def handler(request):
        return httpx.Response(404, json={"detail": "não achado"})

    async with _client(handler) as client:
        with pytest.raises(DataHubNotFound):
            await client.get_municipality("9999999")


async def test_connect_error_maps_to_unavailable():
    def handler(request):
        raise httpx.ConnectError("connection refused", request=request)

    async with _client(handler, max_retries=0) as client:
        with pytest.raises(DataHubUnavailable):
            await client.list_municipalities()


async def test_invalid_json_maps_to_error():
    def handler(request):
        return httpx.Response(200, content="não é json".encode())

    async with _client(handler) as client:
        with pytest.raises(DataHubError):
            await client.list_municipalities()


async def test_circuit_breaker_opens_after_repeated_failures():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(500, json={})

    async with _client(handler, max_retries=0) as client:
        for _ in range(5):
            with pytest.raises(DataHubUnavailable):
                await client.list_municipalities()
        assert client.circuit_open
        # Com o circuito aberto, nem chega a chamar o transporte.
        with pytest.raises(DataHubUnavailable):
            await client.list_municipalities()
    assert calls["n"] == 5


async def test_compare_uses_municipalities_param_not_codes():
    seen = {}

    def handler(request):
        seen["query"] = str(request.url.query)
        return httpx.Response(200, json={"ok": True})

    async with _client(handler) as client:
        await client.compare_municipalities(["3542602", "3514809"])
    # Divergência documentada: o README do Hub diz `codes=`, o código usa `municipalities=`.
    assert "municipalities=3542602" in seen["query"]
    assert "codes=" not in seen["query"]


async def test_geo_methods_usam_rotas_verificadas_do_hub():
    """Fase 5: métodos geoespaciais chamam os endpoints reais do router geo do Hub."""
    seen: list[str] = []

    def handler(request):
        seen.append(str(request.url.path))
        if "geometry" in str(request.url.path):
            return httpx.Response(200, json={"territory_code": "3542602", "area_km2": 722.0})
        if "neighbors" in str(request.url.path):
            return httpx.Response(200, json=[])
        return httpx.Response(200, json=[])

    async with _client(handler) as client:
        geometry = await client.get_municipality_geometry("3542602")
        neighbors = await client.get_municipality_neighbors("3542602")
        spatial = await client.get_spatial_indicators("3542602")
    assert geometry["area_km2"] == 722.0
    assert neighbors == []
    assert spatial == []
    assert "/api/v1/geo/municipalities/3542602/geometry" in seen
    assert "/api/v1/geo/municipalities/3542602/neighbors" in seen
    assert "/api/v1/geo/municipalities/3542602/spatial-indicators" in seen
