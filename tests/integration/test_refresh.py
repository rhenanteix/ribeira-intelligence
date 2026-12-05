"""Teste do refresh de disponibilidade (flow): idempotente, grava snapshots e run."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.infrastructure.database.models import (
    AnalysisRun,
    Base,
    DataAvailability,
)
from ribeira_intelligence.infrastructure.database.session import get_session_factory
from ribeira_intelligence.workflows.refresh_availability import run_refresh
from tests.conftest import FakeDataHubClient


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
    """Contagens via sessão ORM (Connection core devolveria só a 1ª coluna)."""
    factory = get_session_factory(engine)
    async with factory() as session:
        n_avail = (await session.execute(select(func.count()).select_from(DataAvailability))).scalar_one()
        runs = (await session.execute(select(AnalysisRun))).scalars().all()
    return n_avail, runs


async def test_refresh_grava_snapshots_e_run(sqlite_engine):
    result = await run_refresh(
        client=FakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602"]
    )
    assert result["status"] == "completed"
    assert result["snapshots_written"] == 4  # catálogo sintético
    count, runs = await _counts(sqlite_engine)
    assert count == 4
    assert len(runs) == 1
    assert runs[0].status == "completed"
    assert runs[0].summary["snapshots_written"] == 4


async def test_refresh_idempotente_segunda_execucao_nao_duplica(sqlite_engine):
    client = FakeDataHubClient()
    await run_refresh(client=client, engine=sqlite_engine, ibge_codes=["3542602"])
    await run_refresh(client=client, engine=sqlite_engine, ibge_codes=["3542602"])
    count, runs = await _counts(sqlite_engine)
    assert count == 4  # delete + insert por município, sem duplicar
    assert len(runs) == 2  # cada execução registra seu próprio run
