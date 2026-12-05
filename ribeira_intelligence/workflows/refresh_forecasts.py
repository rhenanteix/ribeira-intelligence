"""Flow Prefect: refresh recorrente de projeções (Fase 7).

Projeta os 3 indicadores-padrão (população estimada, PIB, PIB per capita)
para os municípios-piloto, com o método automático (melhor por backtest).
Cada refresh insere novas projeções em ``forecasts`` — o histórico projetado
é rastreável por data de geração, nunca sobrescrito. Não roda por padrão —
agende no Prefect ou rode via ``python -m ribeira_intelligence.workflows.refresh_forecasts``.
"""

from __future__ import annotations

import asyncio
import logging

from prefect import flow, task
from sqlalchemy.ext.asyncio import AsyncEngine

from ..clients.data_hub.client import DataHubClient
from ..core.dependencies import build_data_hub_client
from ..infrastructure.database.session import get_engine
from ..modules.forecasting.service import DEFAULT_MUNICIPALITIES, run_generate_forecasts

logger = logging.getLogger(__name__)

FORECAST_INDICATORS = ["population_estimate", "municipality_gdp", "municipality_gdp_per_capita"]


async def run_forecasts_refresh(
    client: DataHubClient, engine: AsyncEngine, ibge_codes: list[str], horizon: int = 3
) -> dict:
    """Lógica do refresh (usada pelo flow Prefect e pelos testes)."""
    all_forecasts: list[dict] = []
    status = "completed"
    for indicator_id in FORECAST_INDICATORS:
        result = await run_generate_forecasts(
            client=client,
            engine=engine,
            ibge_codes=ibge_codes,
            indicator_id=indicator_id,
            horizon=horizon,
        )
        all_forecasts.extend(result["forecasts"])
        logger.info("projeções geradas: %s (%s)", indicator_id, result["status"])
    return {
        "status": status,
        "municipalities": list(ibge_codes),
        "indicators": list(FORECAST_INDICATORS),
        "forecasts": all_forecasts,
    }


@task(name="refresh-forecasts", retries=1)
def _refresh_sync(ibge_codes: list[str]) -> dict:
    client = build_data_hub_client()
    try:
        return asyncio.run(
            run_forecasts_refresh(client=client, engine=get_engine(), ibge_codes=ibge_codes)
        )
    finally:
        asyncio.run(client.aclose())


@flow(name="refresh-forecasts")
def refresh_forecasts_flow(ibge_codes: list[str] | None = None) -> dict:
    """Flow Prefect — agende com o deployment do Prefect (ver docs/DEPLOYMENT.md)."""
    return _refresh_sync(ibge_codes or DEFAULT_MUNICIPALITIES)


if __name__ == "__main__":
    print(refresh_forecasts_flow())
