"""Flow Prefect: geração recorrente de insights e oportunidades (Fase 4).

Idempotente e reexecutável: regenerar com os mesmos dados não duplica nada
(conteúdo igual só renova o carimbo temporal); conteúdo diferente cria nova
versão e marca a anterior como ``superseded``; condições que deixaram de
existir viram ``expired`` — com histórico preservado. Cada geração é
registrada em ``analysis_runs``. Não roda por padrão — agende no Prefect ou
rode via ``python -m ribeira_intelligence.workflows.refresh_insights``.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone

from prefect import flow, task
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from ..clients.data_hub.client import DataHubClient
from ..core.dependencies import build_data_hub_client
from ..infrastructure.database.models import AnalysisRun
from ..infrastructure.database.session import get_engine, get_session_factory
from ..modules.insights.service import DEFAULT_MUNICIPALITIES, generate_insights_for_municipality
from ..modules.opportunities.service import generate_opportunities_for_municipality

logger = logging.getLogger(__name__)


async def run_insights_refresh(
    client: DataHubClient, engine: AsyncEngine, ibge_codes: list[str]
) -> dict:
    """Lógica do refresh (usada pelo flow Prefect): insights + oportunidades."""
    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc)
    session_factory = get_session_factory(engine)
    totals = {
        "insights_generated": 0,
        "insights_superseded": 0,
        "insights_expired": 0,
        "opportunities_generated": 0,
        "opportunities_superseded": 0,
        "opportunities_expired": 0,
    }
    status = "completed"
    error: str | None = None

    async with session_factory() as session:
        run = AnalysisRun(
            id=uuid.UUID(run_id),
            kind="generate_insights_opportunities",
            ibge_codes=list(ibge_codes),
            status="running",
            started_at=started_at,
        )
        session.add(run)
        await session.commit()
        try:
            for code in ibge_codes:
                insight_counts = await generate_insights_for_municipality(
                    session, client, code, started_at
                )
                totals["insights_generated"] += insight_counts["generated"]
                totals["insights_superseded"] += insight_counts["superseded"]
                totals["insights_expired"] += insight_counts["expired"]
                opp_counts = await generate_opportunities_for_municipality(
                    session, client, code, started_at
                )
                totals["opportunities_generated"] += opp_counts["generated"]
                totals["opportunities_superseded"] += opp_counts["superseded"]
                totals["opportunities_expired"] += opp_counts["expired"]
                logger.info("insights e oportunidades atualizados: %s", code)
            await session.commit()
        except Exception as exc:  # registra a falha no run e propaga
            status = "failed"
            error = str(exc)
            await session.rollback()
            logger.exception("falha na geração de insights/oportunidades")
            raise
        finally:
            finished_at = datetime.now(timezone.utc)
            result = await session.execute(select(AnalysisRun).where(AnalysisRun.id == uuid.UUID(run_id)))
            stored = result.scalar_one()
            stored.status = status
            stored.error = error
            stored.finished_at = finished_at
            stored.summary = {"municipalities": list(ibge_codes), **totals}
            await session.commit()

    return {
        "run_id": run_id,
        "status": status,
        "municipalities": list(ibge_codes),
        **totals,
        "started_at": started_at,
        "finished_at": finished_at,
    }


@task(name="refresh-insights-opportunities", retries=1)
def _refresh_sync(ibge_codes: list[str]) -> dict:
    client = build_data_hub_client()
    try:
        return asyncio.run(run_insights_refresh(client=client, engine=get_engine(), ibge_codes=ibge_codes))
    finally:
        asyncio.run(client.aclose())


@flow(name="refresh-insights-opportunities")
def refresh_insights_opportunities_flow(ibge_codes: list[str] | None = None) -> dict:
    """Flow Prefect — agende com o deployment do Prefect (ver docs/DEPLOYMENT.md)."""
    return _refresh_sync(ibge_codes or DEFAULT_MUNICIPALITIES)


if __name__ == "__main__":
    print(refresh_insights_opportunities_flow())
