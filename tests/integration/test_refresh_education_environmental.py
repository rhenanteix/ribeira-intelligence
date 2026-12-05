"""Teste do refresh de análises educacionais e ambientais (flow): idempotente, grava análises e run."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.infrastructure.database.models import (
    AnalysisRun,
    Base,
    EducationAnalysis,
    EnvironmentalAnalysis,
)
from ribeira_intelligence.infrastructure.database.session import get_session_factory
from ribeira_intelligence.workflows.refresh_education_environmental import (
    run_education_environmental_refresh,
)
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
        education = (await session.execute(select(func.count()).select_from(EducationAnalysis))).scalar_one()
        environmental = (await session.execute(select(func.count()).select_from(EnvironmentalAnalysis))).scalar_one()
        runs = (await session.execute(select(AnalysisRun))).scalars().all()
        kinds = (await session.execute(select(EducationAnalysis.kind))).scalars().all()
    return education, environmental, runs, kinds


async def test_refresh_educacao_meio_ambiente_grava_analises_e_run(sqlite_engine):
    result = await run_education_environmental_refresh(
        client=TourismFakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602"]
    )
    assert result["status"] == "completed"
    assert result["analyses_written"] == 10  # 5 educação + 5 meio ambiente
    education, environmental, runs, kinds = await _counts(sqlite_engine)
    assert education == 5
    assert environmental == 5
    assert sorted(kinds) == ["courses", "institutions", "opportunities", "overview", "skills_gap"]
    assert len(runs) == 1
    assert runs[0].kind == "refresh_education_environmental_analyses"
    assert runs[0].status == "completed"


async def test_refresh_educacao_meio_ambiente_idempotente(sqlite_engine):
    client = TourismFakeDataHubClient()
    await run_education_environmental_refresh(client=client, engine=sqlite_engine, ibge_codes=["3542602"])
    await run_education_environmental_refresh(client=client, engine=sqlite_engine, ibge_codes=["3542602"])
    education, environmental, runs, _ = await _counts(sqlite_engine)
    assert education == 5  # delete + insert por município+kind, sem duplicar
    assert environmental == 5
    assert len(runs) == 2
