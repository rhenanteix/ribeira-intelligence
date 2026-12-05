"""Cliente HTTP do Ribeira Data Hub.

Contratos usados aqui foram VERIFICADOS no código do Data Hub
(``rhenanteix/data-hub-ribeira``) — ver ``docs/DATA_HUB_INTEGRATION.md``.
Não chame endpoints que só existem no README dele e não no código.

Garantias do cliente:
- timeout configurável (padrão 30 s);
- retry com backoff exponencial SÓ para falhas transitórias (429 e 5xx);
- tratamento explícito de rate limit (respeita ``Retry-After`` quando presente);
- circuit-breaker simples: após N falhas consecutivas, falha rápido por um tempo;
- cache em memória com TTL configurável, apenas para GETs bem-sucedidos;
- logging estruturado, sem registrar a API key;
- nunca inventa dados: erro do Hub vira exceção tipada, nunca valor 0.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any

import httpx

from ...core.exceptions import (
    DataHubError,
    DataHubNotFound,
    DataHubRateLimited,
    DataHubUnavailable,
)
from ...core.metrics import METRICS

logger = logging.getLogger(__name__)

# Endpoints VERIFICADOS no código do Data Hub (não inventar outros).
_TRANSIENT_STATUS = {429, 500, 502, 503, 504}
_CIRCUIT_FAILURE_THRESHOLD = 5
_CIRCUIT_OPEN_SECONDS = 60.0


def _operation_name(path: str) -> str:
    """Nome estável da operação para métricas: códigos IBGE viram ``{id}``."""
    path = re.sub(r"/\d+", "/{id}", path)
    return path.lstrip("/")


class DataHubClient:
    """Cliente assíncrono do Data Hub (httpx). Uso: ``async with`` ou lifespan."""

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        timeout: float = 30.0,
        max_retries: int = 3,
        cache_ttl_seconds: int = 300,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.cache_ttl_seconds = cache_ttl_seconds
        headers = {"Accept": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers=headers,
            timeout=timeout,
            transport=transport,
            # Não herdar proxy do ambiente do processo (o NO_PROXY da infra
            # contém IPv6 entre colchetes que o httpx não consegue parsear).
            trust_env=False,
        )
        self._cache: dict[str, tuple[float, Any]] = {}
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0

    async def __aenter__(self) -> "DataHubClient":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    # -- estado do circuit-breaker / cache (útil para testes e observabilidade) --
    @property
    def circuit_open(self) -> bool:
        return time.monotonic() < self._circuit_open_until

    def cache_clear(self) -> None:
        self._cache.clear()

    # -- núcleo -----------------------------------------------------------------
    def _cache_key(self, method: str, path: str, params: dict[str, Any] | None) -> str:
        params_part = "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
        return f"{method}:{path}?{params_part}"

    def _cache_get(self, key: str) -> Any | None:
        entry = self._cache.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            del self._cache[key]
            return None
        return value

    def _cache_put(self, key: str, value: Any) -> None:
        if self.cache_ttl_seconds > 0:
            self._cache[key] = (time.monotonic() + self.cache_ttl_seconds, value)

    def _record_success(self) -> None:
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0

    def _record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= _CIRCUIT_FAILURE_THRESHOLD:
            self._circuit_open_until = time.monotonic() + _CIRCUIT_OPEN_SECONDS
            logger.warning(
                "circuit-breaker do Data Hub aberto após %d falhas consecutivas",
                self._consecutive_failures,
            )

    async def _do_request(
        self, method: str, path: str, params: dict[str, Any] | None = None
    ) -> Any:
        if self.circuit_open:
            raise DataHubUnavailable("Data Hub temporariamente indisponível (circuit-breaker aberto).")
        cache_key = self._cache_key(method, path, params)
        if method == "GET":
            cached = self._cache_get(cache_key)
            if cached is not None:
                logger.debug("cache hit do Data Hub: %s", cache_key)
                return cached

        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = await self._client.request(method, path, params=params)
            except (httpx.ConnectError, httpx.TimeoutException) as exc:
                # Falha de rede/timeout: transitória — tenta de novo com backoff.
                last_error = exc
                logger.warning("falha de rede no Data Hub (%s), tentativa %d", path, attempt + 1)
                if attempt < self.max_retries:
                    await asyncio.sleep(2**attempt)
                    continue
                self._record_failure()
                raise DataHubUnavailable(f"Não foi possível conectar ao Data Hub: {exc}") from exc
            except httpx.HTTPError as exc:  # erro de transporte não transitório
                self._record_failure()
                raise DataHubUnavailable(f"Erro de transporte ao falar com o Data Hub: {exc}") from exc

            if response.status_code == 404:
                self._record_success()
                raise DataHubNotFound(f"Recurso não encontrado no Data Hub: {method} {path}")
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else float(2**attempt)
                logger.warning("rate limit do Data Hub em %s; aguardando %.0fs", path, wait)
                if attempt < self.max_retries:
                    await asyncio.sleep(wait)
                    continue
                self._record_failure()
                raise DataHubRateLimited()
            if response.status_code in _TRANSIENT_STATUS:
                last_error = DataHubError(f"Data Hub retornou HTTP {response.status_code} em {path}")
                logger.warning("erro transitório do Data Hub (%d) em %s", response.status_code, path)
                if attempt < self.max_retries:
                    await asyncio.sleep(2**attempt)
                    continue
                self._record_failure()
                raise DataHubUnavailable(f"Data Hub retornou HTTP {response.status_code} em {path}")
            if response.status_code >= 400:
                self._record_failure()
                raise DataHubError(f"Data Hub retornou HTTP {response.status_code} em {path}")

            # Sucesso: valida o contrato mínimo (JSON).
            try:
                payload = response.json()
            except ValueError as exc:
                self._record_failure()
                raise DataHubError(f"Resposta do Data Hub não é JSON válido: {path}") from exc
            self._record_success()
            if method == "GET":
                self._cache_put(cache_key, payload)
            return payload

        # Inalcançável na prática, mas mantém o tipador e o fluxo explícitos.
        assert last_error is not None
        raise DataHubUnavailable(str(last_error))

    async def _request(
        self, method: str, path: str, params: dict[str, Any] | None = None
    ) -> Any:
        """Envolve ``_do_request`` com registro de métricas (Fase 8).

        O resultado (ok/not_found/rate_limited/error) e a latência vão para
        ``core.metrics`` — usados por ``GET /metrics`` e por
        ``/system/integrations/status``. Não altera o comportamento do cliente.
        """
        started = time.monotonic()
        try:
            result = await self._do_request(method, path, params)
        except DataHubNotFound:
            METRICS.record_data_hub_call(_operation_name(path), "not_found", round((time.monotonic() - started) * 1000, 1))
            raise
        except DataHubRateLimited:
            METRICS.record_data_hub_call(_operation_name(path), "rate_limited", round((time.monotonic() - started) * 1000, 1))
            raise
        except DataHubError:
            METRICS.record_data_hub_call(_operation_name(path), "error", round((time.monotonic() - started) * 1000, 1))
            raise
        METRICS.record_data_hub_call(_operation_name(path), "ok", round((time.monotonic() - started) * 1000, 1))
        return result

    # -- health ------------------------------------------------------------------
    async def health_check(self) -> dict[str, Any]:
        """GET /health/live — retorna {"status": "ok"} quando o Hub está no ar."""
        started = time.monotonic()
        try:
            payload = await self._request("GET", "/health/live")
        except DataHubError:
            raise
        latency_ms = round((time.monotonic() - started) * 1000, 1)
        status = payload.get("status") if isinstance(payload, dict) else None
        return {"reachable": status == "ok", "status": status, "latency_ms": latency_ms}

    # -- municípios ---------------------------------------------------------------
    async def list_municipalities(
        self, uf: str | None = None, name: str | None = None
    ) -> Any:
        params: dict[str, Any] = {}
        if uf:
            params["uf"] = uf
        if name:
            params["name"] = name
        return await self._request("GET", "/api/v1/municipalities", params or None)

    async def get_municipality(self, ibge_code: str) -> Any:
        return await self._request("GET", f"/api/v1/municipalities/{ibge_code}")

    async def get_municipality_indicators(
        self, ibge_code: str, indicator: str | None = None, period: str | None = None
    ) -> Any:
        params: dict[str, Any] = {}
        if indicator:
            params["indicator"] = indicator
        if period:
            params["period"] = period
        return await self._request(
            "GET", f"/api/v1/municipalities/{ibge_code}/indicators", params or None
        )

    async def compare_municipalities(
        self,
        codes: list[str],
        indicators: list[str] | None = None,
        period: str | None = None,
        period_policy: str = "latest_common",
    ) -> Any:
        """GET /api/v1/municipalities/compare — ATENÇÃO: o parâmetro é `municipalities=`."""
        params: dict[str, Any] = {
            "municipalities": ",".join(codes),
            "period_policy": period_policy,
        }
        if indicators:
            params["indicators"] = ",".join(indicators)
        if period:
            params["period"] = period
        return await self._request("GET", "/api/v1/municipalities/compare", params)

    async def get_compare_metadata(self, codes: list[str]) -> Any:
        params: dict[str, Any] = {"municipalities": ",".join(codes)}
        return await self._request("GET", "/api/v1/municipalities/compare/metadata", params)

    # -- resumos (router summary do Hub, verificado na Fase 3) -------------------
    async def get_municipality_summary(self, ibge_code: str) -> Any:
        """GET /api/v1/municipalities/{code}/summary — território + observações."""
        return await self._request("GET", f"/api/v1/municipalities/{ibge_code}/summary")

    async def get_tourism_summary(self, ibge_code: str) -> Any:
        """GET /api/v1/municipalities/{code}/tourism/summary — prestadores (silver.tourism_providers).

        Atenção: o conector Cadastur do Hub tem ``collect()`` vazio (stub) —
        a tabela pode estar vazia mesmo com o endpoint existindo. O serviço
        trata lista vazia como indisponível, nunca como zero prestadores.
        """
        return await self._request("GET", f"/api/v1/municipalities/{ibge_code}/tourism/summary")

    async def get_tourism_profile(self, ibge_code: str) -> Any:
        """GET /api/v1/municipalities/{code}/tourism-profile — território + prestadores + derivados."""
        return await self._request("GET", f"/api/v1/municipalities/{ibge_code}/tourism-profile")

    async def get_economy_summary(self, ibge_code: str) -> Any:
        return await self._request("GET", f"/api/v1/municipalities/{ibge_code}/economy/summary")

    async def get_demography_summary(self, ibge_code: str) -> Any:
        return await self._request("GET", f"/api/v1/municipalities/{ibge_code}/demography/summary")

    async def get_derived_indicators(self, ibge_code: str) -> Any:
        return await self._request("GET", f"/api/v1/municipalities/{ibge_code}/derived-indicators")

    # -- geoespacial (router geospatial do Hub, verificado na Fase 5) ------------
    async def get_municipality_geometry(self, ibge_code: str, simplified: bool = False) -> Any:
        """GET /api/v1/geo/municipalities/{code}/geometry — área, centróide, bbox (GeoJSON).

        Lê ``silver.municipality_geometries`` no Hub; 404 quando a geometria
        não foi carregada. Não é indicador ambiental — é contexto territorial.
        """
        params: dict[str, Any] = {"simplified": simplified} if simplified else {}
        return await self._request(
            "GET", f"/api/v1/geo/municipalities/{ibge_code}/geometry", params or None
        )

    async def get_municipality_neighbors(self, ibge_code: str) -> Any:
        """GET /api/v1/geo/municipalities/{code}/neighbors — municípios vizinhos."""
        return await self._request("GET", f"/api/v1/geo/municipalities/{ibge_code}/neighbors")

    async def get_spatial_indicators(
        self, ibge_code: str, indicator: str | None = None, period: str | None = None
    ) -> Any:
        """GET /api/v1/geo/municipalities/{code}/spatial-indicators — gold.spatial_indicators."""
        params: dict[str, Any] = {}
        if indicator:
            params["indicator"] = indicator
        if period:
            params["period"] = period
        return await self._request(
            "GET", f"/api/v1/geo/municipalities/{ibge_code}/spatial-indicators", params or None
        )

    # -- indicadores ---------------------------------------------------------------
    async def list_indicators(self) -> Any:
        return await self._request("GET", "/api/v1/indicators")

    async def get_indicator_observations(self, indicator_code: str) -> Any:
        return await self._request("GET", f"/api/v1/indicators/{indicator_code}/observations")

    async def get_indicator_history(
        self, indicator_code: str, territory: str | None = None, limit: int = 100
    ) -> Any:
        params: dict[str, Any] = {"limit": limit}
        if territory:
            params["territory"] = territory
        return await self._request("GET", f"/api/v1/indicators/{indicator_code}/history", params)

    async def get_indicator_metadata(self, indicator_code: str) -> Any:
        return await self._request("GET", f"/api/v1/indicators/{indicator_code}/metadata")
