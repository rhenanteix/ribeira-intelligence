"""Teste do refresh de análises econômicas (flow): idempotente, grava análises e run."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.infrastructure.database.models import (
    AnalysisRun,
    Base,
    EconomicAnalysis,
)
from ribeira_intelligence.infrastructure.database.session import get_session_factory
from ribeira_intelligence.workflows.refresh_economic_analyses import run_economic_refresh
from tests.conftest import EconomicFakeDataHubClient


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
        n = (await session.execute(select(func.count()).select_from(EconomicAnalysis))).scalar_one()
        runs = (await session.execute(select(AnalysisRun))).scalars().all()
        kinds = (await session.execute(select(EconomicAnalysis.kind))).scalars().all()
    return n, runs, kinds


async def test_refresh_economico_grava_analises_e_run(sqlite_engine):
    result = await run_economic_refresh(
        client=EconomicFakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602"]
    )
    assert result["status"] == "completed"
    assert result["analyses_written"] == 3  # overview + trends + opportunities
    count, runs, kinds = await _counts(sqlite_engine)
    assert count == 3
    assert sorted(kinds) == ["opportunities", "overview", "trends"]
    assert len(runs) == 1
    assert runs[0].kind == "refresh_economic_analyses"
    assert runs[0].status == "completed"


async def test_refresh_economico_idempotente(sqlite_engine):
    client = EconomicFakeDataHubClient()
    await run_economic_refresh(client=client, engine=sqlite_engine, ibge_codes=["3542602"])
    await run_economic_refresh(client=client, engine=sqlite_engine, ibge_codes=["3542602"])
    count, runs, _ = await _counts(sqlite_engine)
    assert count == 3  # delete + insert por município+kind, sem duplicar
    assert len(runs) == 2
