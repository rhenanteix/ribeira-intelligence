"""Teste do refresh de análises turísticas e empresariais (flow): idempotente, grava análises e run."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.infrastructure.database.models import (
    AnalysisRun,
    Base,
    BusinessAnalysis,
    TourismAnalysis,
)
from ribeira_intelligence.infrastructure.database.session import get_session_factory
from ribeira_intelligence.workflows.refresh_tourism_business import run_tourism_business_refresh
from tests.conftest import TourismFakeDataHubClient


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
        tourism = (await session.execute(select(func.count()).select_from(TourismAnalysis))).scalar_one()
        business = (await session.execute(select(func.count()).select_from(BusinessAnalysis))).scalar_one()
        runs = (await session.execute(select(AnalysisRun))).scalars().all()
        kinds = (await session.execute(select(TourismAnalysis.kind))).scalars().all()
    return tourism, business, runs, kinds


async def test_refresh_turismo_empresas_grava_analises_e_run(sqlite_engine):
    result = await run_tourism_business_refresh(
        client=TourismFakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602"]
    )
    assert result["status"] == "completed"
    assert result["analyses_written"] == 6  # 3 turismo + 3 empresas
    tourism, business, runs, kinds = await _counts(sqlite_engine)
    assert tourism == 3
    assert business == 3
    assert sorted(kinds) == ["opportunities", "overview", "supply"]
    assert len(runs) == 1
    assert runs[0].kind == "refresh_tourism_business_analyses"
    assert runs[0].status == "completed"


async def test_refresh_turismo_empresas_idempotente(sqlite_engine):
    client = TourismFakeDataHubClient()
    await run_tourism_business_refresh(client=client, engine=sqlite_engine, ibge_codes=["3542602"])
    await run_tourism_business_refresh(client=client, engine=sqlite_engine, ibge_codes=["3542602"])
    tourism, business, runs, _ = await _counts(sqlite_engine)
    assert tourism == 3  # delete + insert por município+kind, sem duplicar
    assert business == 3
    assert len(runs) == 2
