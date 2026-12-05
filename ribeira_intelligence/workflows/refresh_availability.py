"""Flow Prefect: refresh de disponibilidade de dados.

Idempotente e reexecutável: para cada município, os snapshots de
``data_availability`` são substituídos (delete + insert por município) e a
execução é registrada em ``analysis_runs``. Não roda por padrão — agende no
Prefect ou dispare via POST /api/v1/system/refresh-availability.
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
from ..infrastructure.database.models import AnalysisRun, DataAvailability
from ..infrastructure.database.session import get_engine, get_session_factory
from ..modules.data_quality.service import check_availability

logger = logging.getLogger(__name__)

DEFAULT_MUNICIPALITIES = ["3542602", "3514809"]  # Registro/SP e Eldorado/SP


async def run_refresh(
    client: DataHubClient, engine: AsyncEngine, ibge_codes: list[str]
) -> dict:
    """Lógica do refresh (usada pelo flow Prefect e pelo endpoint manual)."""
    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc)
    session_factory = get_session_factory(engine)
    snapshots_written = 0
    status = "completed"
    error: str | None = None

    async with session_factory() as session:
        run = AnalysisRun(
            id=uuid.UUID(run_id),
            kind="refresh_data_availability",
            ibge_codes=list(ibge_codes),
            status="running",
            started_at=started_at,
        )
        session.add(run)
        await session.commit()
        try:
            for code in ibge_codes:
                availability = await check_availability(client, code)
                await session.execute(
                    delete(DataAvailability).where(DataAvailability.ibge_code == code)
                )
                for item in availability.items:
                    session.add(
                        DataAvailability(
                            ibge_code=code,
                            indicator_code=item.indicator,
                            status=item.status,
                            reference_period=item.reference_period,
                            source="ribeira-data-hub",
                            checked_at=availability.checked_at,
                        )
                    )
                snapshots_written += len(availability.items)
                logger.info(
                    "disponibilidade atualizada: %s (%d indicadores, cobertura %s)",
                    code,
                    availability.total_indicators,
                    availability.coverage,
                )
            await session.commit()
        except Exception as exc:  # registra a falha no run e propaga
            status = "failed"
            error = str(exc)
            await session.rollback()
            logger.exception("falha no refresh de disponibilidade")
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
                "snapshots_written": snapshots_written,
            }
            await session.commit()

    return {
        "run_id": run_id,
        "status": status,
        "municipalities": list(ibge_codes),
        "snapshots_written": snapshots_written,
        "started_at": started_at,
        "finished_at": finished_at,
    }


@task(name="refresh-one-municipality", retries=1)
def _refresh_sync(ibge_codes: list[str]) -> dict:
    client = build_data_hub_client()
    try:
        return asyncio.run(run_refresh(client=client, engine=get_engine(), ibge_codes=ibge_codes))
    finally:
        asyncio.run(client.aclose())


@flow(name="refresh-data-availability")
def refresh_data_availability_flow(ibge_codes: list[str] | None = None) -> dict:
    """Flow Prefect — agende com o deployment do Prefect (ver docs/DEPLOYMENT.md)."""
    return _refresh_sync(ibge_codes or DEFAULT_MUNICIPALITIES)


if __name__ == "__main__":
    print(refresh_data_availability_flow())
