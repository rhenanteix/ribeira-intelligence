"""Flow Prefect: refresh de análises econômicas (Fase 2).

Idempotente e reexecutável: para cada município, as análises econômicas
(overview, trends, opportunities) são substituídas (delete + insert por
município+kind) e a execução é registrada em ``analysis_runs``. Não roda por
padrão — agende no Prefect ou rode via ``python -m ribeira_intelligence.workflows.refresh_economic_analyses``.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone

from prefect import flow, task
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine

from ..clients.data_hub.client import DataHubClient
from ..core.dependencies import build_data_hub_client
from ..infrastructure.database.models import AnalysisRun, EconomicAnalysis
from ..infrastructure.database.session import get_engine, get_session_factory
from ..modules.economic.service import get_opportunities, get_overview, get_trends

logger = logging.getLogger(__name__)

DEFAULT_MUNICIPALITIES = ["3542602", "3514809"]  # Registro/SP e Eldorado/SP


async def run_economic_refresh(
    client: DataHubClient, engine: AsyncEngine, ibge_codes: list[str]
) -> dict:
    """Lógica do refresh (usada pelo flow Prefect)."""
    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc)
    session_factory = get_session_factory(engine)
    analyses_written = 0
    status = "completed"
    error: str | None = None

    async with session_factory() as session:
        run = AnalysisRun(
            id=uuid.UUID(run_id),
            kind="refresh_economic_analyses",
            ibge_codes=list(ibge_codes),
            status="running",
            started_at=started_at,
        )
        session.add(run)
        await session.commit()
        try:
            for code in ibge_codes:
                overview = await get_overview(client, code)
                trends = await get_trends(client, code)
                opportunities = await get_opportunities(client, code)
                for kind, result, reference_period in (
                    ("overview", overview.model_dump(mode="json"), None),
                    ("trends", trends.model_dump(mode="json"), None),
                    ("opportunities", opportunities.model_dump(mode="json"), None),
                ):
                    await session.execute(
                        delete(EconomicAnalysis).where(
                            EconomicAnalysis.ibge_code == code,
                            EconomicAnalysis.kind == kind,
                        )
                    )
                    session.add(
                        EconomicAnalysis(
                            ibge_code=code,
                            kind=kind,
                            reference_period=reference_period,
                            methodology=overview.methodology,
                            result=result,
                        )
                    )
                    analyses_written += 1
                logger.info("análises econômicas atualizadas: %s", code)
            await session.commit()
        except Exception as exc:  # registra a falha no run e propaga
            status = "failed"
            error = str(exc)
            await session.rollback()
            logger.exception("falha no refresh de análises econômicas")
            raise
        finally:
            finished_at = datetime.now(timezone.utc)
            result = await session.execute(select(AnalysisRun).where(AnalysisRun.id == uuid.UUID(run_id)))
            stored = result.scalar_one()
            stored.status = status
            stored.error = error
            stored.finished_at = finished_at
            stored.summary = {
                "municipalities": list(ibge_codes),
                "analyses_written": analyses_written,
            }
            await session.commit()

    return {
        "run_id": run_id,
        "status": status,
        "municipalities": list(ibge_codes),
        "analyses_written": analyses_written,
        "started_at": started_at,
        "finished_at": finished_at,
    }


@task(name="refresh-economic-analyses", retries=1)
def _refresh_sync(ibge_codes: list[str]) -> dict:
    client = build_data_hub_client()
    try:
        return asyncio.run(run_economic_refresh(client=client, engine=get_engine(), ibge_codes=ibge_codes))
    finally:
        asyncio.run(client.aclose())


@flow(name="refresh-economic-analyses")
def refresh_economic_analyses_flow(ibge_codes: list[str] | None = None) -> dict:
    """Flow Prefect — agende com o deployment do Prefect (ver docs/DEPLOYMENT.md)."""
    return _refresh_sync(ibge_codes or DEFAULT_MUNICIPALITIES)


if __name__ == "__main__":
    print(refresh_economic_analyses_flow())
