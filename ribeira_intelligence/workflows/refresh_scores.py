"""Flow Prefect: refresh de índices compostos (Fase 6).

Idempotente e reexecutável: para cada município, os índices pedidos são
recalculados e persistidos (upsert por município+índice em ``score_results``)
e a execução é registrada em ``analysis_runs``. Não roda por padrão — agende
no Prefect ou rode via
``python -m ribeira_intelligence.workflows.refresh_scores``.
"""

from __future__ import annotations

import asyncio
import logging

from prefect import flow, task

from ..core.dependencies import build_data_hub_client
from ..infrastructure.database.session import get_engine
from ..modules.scoring import persistence

logger = logging.getLogger(__name__)

DEFAULT_MUNICIPALITIES = ["3542602", "3514809"]  # Registro/SP e Eldorado/SP


@task(name="refresh-scores", retries=1)
def _refresh_sync(ibge_codes: list[str], index_ids: list[str] | None = None) -> dict:
    client = build_data_hub_client()
    try:
        return asyncio.run(
            persistence.run_calculate_scores(
                client=client,
                engine=get_engine(),
                ibge_codes=ibge_codes,
                index_ids=index_ids,
            )
        )
    finally:
        asyncio.run(client.aclose())


@flow(name="refresh-scores")
def refresh_scores_flow(
    ibge_codes: list[str] | None = None, index_ids: list[str] | None = None
) -> dict:
    """Flow Prefect — agende com o deployment do Prefect (ver docs/DEPLOYMENT.md)."""
    return _refresh_sync(ibge_codes or DEFAULT_MUNICIPALITIES, index_ids)


if __name__ == "__main__":
    print(refresh_scores_flow())
