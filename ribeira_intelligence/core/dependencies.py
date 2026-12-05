"""Dependências FastAPI: cliente do Data Hub (via app.state) e sessão de banco."""

from __future__ import annotations

from fastapi import Request

from ..clients.data_hub.client import DataHubClient
from ..core.config import get_settings


def get_data_hub_client(request: Request) -> DataHubClient:
    """Retorna o cliente criado no lifespan (ou cria um sob demanda)."""
    client = getattr(request.app.state, "data_hub_client", None)
    if client is not None:
        return client
    settings = get_settings()
    client = DataHubClient(
        base_url=settings.data_hub_base_url,
        api_key=settings.data_hub_api_key,
        timeout=settings.data_hub_timeout,
        max_retries=settings.data_hub_max_retries,
        cache_ttl_seconds=settings.data_hub_cache_ttl_seconds,
    )
    request.app.state.data_hub_client = client
    return client


def build_data_hub_client() -> DataHubClient:
    settings = get_settings()
    return DataHubClient(
        base_url=settings.data_hub_base_url,
        api_key=settings.data_hub_api_key,
        timeout=settings.data_hub_timeout,
        max_retries=settings.data_hub_max_retries,
        cache_ttl_seconds=settings.data_hub_cache_ttl_seconds,
    )
