"""Teste do flow de geração de insights e oportunidades (Fase 4): idempotente."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.infrastructure.database.models import (
    AnalysisRun,
    Base,
    Insight,
    OpportunityRecord,
)
from ribeira_intelligence.infrastructure.database.session import get_session_factory
from ribeira_intelligence.workflows.refresh_insights import run_insights_refresh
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
        insights = (await session.execute(select(func.count()).select_from(Insight))).scalar_one()
        opps = (await session.execute(select(func.count()).select_from(OpportunityRecord))).scalar_one()
        runs = (await session.execute(select(AnalysisRun))).scalars().all()
    return insights, opps, runs


async def test_refresh_insights_grava_insights_oportunidades_e_run(sqlite_engine):
    result = await run_insights_refresh(
        client=TourismFakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602", "3514809"]
    )
    assert result["status"] == "completed"
    # Registro: 46 insights + 4 oportunidades; Eldorado: 45 insights + 3 oportunidades
    # (Fase 5: +17 lacunas por município — 9 educação + 8 ambiental).
    assert result["insights_generated"] == 91
    assert result["opportunities_generated"] == 7
    insights, opps, runs = await _counts(sqlite_engine)
    assert insights == 91
    assert opps == 7
    assert len(runs) == 1
    assert runs[0].kind == "generate_insights_opportunities"
    assert runs[0].status == "completed"


async def test_refresh_insights_idempotente(sqlite_engine):
    client = TourismFakeDataHubClient()
    await run_insights_refresh(client=client, engine=sqlite_engine, ibge_codes=["3542602"])
    await run_insights_refresh(client=client, engine=sqlite_engine, ibge_codes=["3542602"])
    insights, opps, runs = await _counts(sqlite_engine)
    assert insights == 46  # regenerar com os mesmos dados não duplica
    assert opps == 4
    assert len(runs) == 2  # cada execução registra seu run (rastreabilidade)
