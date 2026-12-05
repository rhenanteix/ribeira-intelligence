"""Teste do flow Prefect de refresh de scores (Fase 6) — idempotente."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.infrastructure.database.models import AnalysisRun, Base, ScoreResult
from ribeira_intelligence.infrastructure.database.session import get_session_factory
from ribeira_intelligence.modules.scoring.persistence import run_calculate_scores
from tests.conftest import ScoringFakeDataHubClient


@pytest.fixture
async def sqlite_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


async def _counts(engine):
    factory = get_session_factory(engine)
    async with factory() as session:
        scores = (await session.execute(select(func.count()).select_from(ScoreResult))).scalar_one()
        runs = (await session.execute(select(func.count()).select_from(AnalysisRun))).scalar_one()
    return scores, runs


async def test_refresh_scores_grava_resultados_e_run(sqlite_engine):
    result = await run_calculate_scores(
        client=ScoringFakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602"]
    )
    assert result["status"] == "completed"
    assert len(result["calculated"]) == 3
    assert len(result["unavailable"]) == 3
    scores, runs = await _counts(sqlite_engine)
    assert scores == 6  # 3 calculados + 3 indisponíveis persistidos (cobertura registrada)
    assert runs == 1


async def test_refresh_scores_idempotente(sqlite_engine):
    await run_calculate_scores(
        client=ScoringFakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602"]
    )
    await run_calculate_scores(
        client=ScoringFakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602"]
    )
    scores, runs = await _counts(sqlite_engine)
    assert scores == 6  # upsert: sem duplicar
    assert runs == 2
