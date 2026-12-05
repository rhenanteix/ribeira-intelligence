"""Flow Prefect: refresh de análises turísticas e empresariais (Fase 3).

Idempotente e reexecutável: para cada município, as análises (turismo:
overview, supply, opportunities; empresas: overview, segments, market_gaps)
são substituídas (delete + insert por município+kind) e a execução é
registrada em ``analysis_runs``. Não roda por padrão — agende no Prefect ou
rode via ``python -m ribeira_intelligence.workflows.refresh_tourism_business``.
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
from ..infrastructure.database.models import (
    AnalysisRun,
    BusinessAnalysis,
    TourismAnalysis,
)
from ..infrastructure.database.session import get_engine, get_session_factory
from ..modules.business.service import (
    get_market_gaps,
    get_segments,
)
from ..modules.business.service import (
    get_overview as get_business_overview,
)
from ..modules.tourism.service import (
    get_opportunities as get_tourism_opportunities,
)
from ..modules.tourism.service import get_overview as get_tourism_overview
from ..modules.tourism.service import get_supply as get_tourism_supply

logger = logging.getLogger(__name__)

DEFAULT_MUNICIPALITIES = ["3542602", "3514809"]  # Registro/SP e Eldorado/SP


async def run_tourism_business_refresh(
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
            kind="refresh_tourism_business_analyses",
            ibge_codes=list(ibge_codes),
            status="running",
            started_at=started_at,
        )
        session.add(run)
        await session.commit()
        try:
            for code in ibge_codes:
                tourism = (
                    ("overview", await get_tourism_overview(client, code)),
                    ("supply", await get_tourism_supply(client, code)),
                    ("opportunities", await get_tourism_opportunities(client, code)),
                )
                business = (
                    ("overview", await get_business_overview(client, code)),
                    ("segments", await get_segments(client, code)),
                    ("market_gaps", await get_market_gaps(client, code)),
                )
                methodology = tourism[0][1].methodology
                for kind, result in tourism:
                    await session.execute(
                        delete(TourismAnalysis).where(
                            TourismAnalysis.ibge_code == code,
                            TourismAnalysis.kind == kind,
                        )
                    )
                    session.add(
                        TourismAnalysis(
                            ibge_code=code,
                            kind=kind,
                            reference_period=None,
                            methodology=methodology,
                            result=result.model_dump(mode="json"),
                        )
                    )
                    analyses_written += 1
                for kind, result in business:
                    await session.execute(
                        delete(BusinessAnalysis).where(
                            BusinessAnalysis.ibge_code == code,
                            BusinessAnalysis.kind == kind,
                        )
                    )
                    session.add(
                        BusinessAnalysis(
                            ibge_code=code,
                            kind=kind,
                            reference_period=None,
                            methodology=result.methodology,
                            result=result.model_dump(mode="json"),
                        )
                    )
                    analyses_written += 1
                logger.info("análises de turismo/empresas atualizadas: %s", code)
            await session.commit()
        except Exception as exc:  # registra a falha no run e propaga
            status = "failed"
            error = str(exc)
            await session.rollback()
            logger.exception("falha no refresh de análises de turismo/empresas")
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


@task(name="refresh-tourism-business-analyses", retries=1)
def _refresh_sync(ibge_codes: list[str]) -> dict:
    client = build_data_hub_client()
    try:
        return asyncio.run(run_tourism_business_refresh(client=client, engine=get_engine(), ibge_codes=ibge_codes))
    finally:
        asyncio.run(client.aclose())


@flow(name="refresh-tourism-business-analyses")
def refresh_tourism_business_analyses_flow(ibge_codes: list[str] | None = None) -> dict:
    """Flow Prefect — agende com o deployment do Prefect (ver docs/DEPLOYMENT.md)."""
    return _refresh_sync(ibge_codes or DEFAULT_MUNICIPALITIES)


if __name__ == "__main__":
    print(refresh_tourism_business_analyses_flow())
