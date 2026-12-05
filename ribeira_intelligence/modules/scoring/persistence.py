"""Persistência dos scores calculados (Fase 6) — upsert por município+índice."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine

from ...clients.data_hub.client import DataHubClient
from ...infrastructure.database.models import AnalysisRun, ScoreResult
from ...infrastructure.database.session import get_session_factory
from . import service
from .catalog import get_index, list_indices


async def run_calculate_scores(
    client: DataHubClient,
    engine: AsyncEngine,
    ibge_codes: list[str],
    index_ids: list[str] | None = None,
) -> dict:
    """Calcula e persiste os índices pedidos (upsert por município+índice)."""
    from ...domain.entities import validate_ibge_code

    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc)
    session_factory = get_session_factory(engine)
    definitions = (
        [get_index(i) for i in index_ids if get_index(i) is not None]
        if index_ids
        else list_indices()
    )
    calculated: list[str] = []
    unavailable: list[str] = []
    limitations: list[str] = []
    status = "completed"
    error: str | None = None

    async with session_factory() as session:
        run = AnalysisRun(
            id=uuid.UUID(run_id),
            kind="calculate_scores",
            ibge_codes=list(ibge_codes),
            status="running",
            started_at=started_at,
        )
        session.add(run)
        await session.commit()
        try:
            for code in ibge_codes:
                validate_ibge_code(code)
                for definition in definitions:
                    result = await service.compute_index(client, code, definition)
                    await session.execute(
                        delete(ScoreResult).where(
                            ScoreResult.ibge_code == code,
                            ScoreResult.index_id == definition.index_id,
                        )
                    )
                    session.add(
                        ScoreResult(
                            ibge_code=code,
                            index_id=definition.index_id,
                            methodology_version=result.methodology_version,
                            reference_region=result.reference_region,
                            reference_period=result.reference_period,
                            coverage=result.coverage,
                            score=result.score,
                            status=result.status,
                            components=[c.model_dump(mode="json") for c in result.components],
                            limitations=list(result.limitations),
                            result=result.model_dump(mode="json"),
                        )
                    )
                    if result.status == "available":
                        calculated.append(f"{code}:{definition.index_id}")
                    else:
                        unavailable.append(f"{code}:{definition.index_id}")
                    limitations.extend(result.limitations)
            await session.commit()
        except Exception as exc:  # registra a falha no run e propaga
            status = "failed"
            error = str(exc)
            await session.rollback()
            raise
        finally:
            finished_at = datetime.now(timezone.utc)
            stored = (
                await session.execute(
                    select(AnalysisRun).where(AnalysisRun.id == uuid.UUID(run_id))
                )
            ).scalar_one()
            stored.status = status
            stored.error = error
            stored.finished_at = finished_at
            stored.summary = {
                "municipalities": list(ibge_codes),
                "calculated": calculated,
                "unavailable": unavailable,
            }
            await session.commit()

    return {
        "run_id": run_id,
        "status": status,
        "municipalities": list(ibge_codes),
        "calculated": calculated,
        "unavailable": unavailable,
        "limitations": sorted(set(limitations)),
        "started_at": started_at,
        "finished_at": finished_at,
    }
