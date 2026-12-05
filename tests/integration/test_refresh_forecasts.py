"""Teste do flow Prefect de refresh de projeções (Fase 7) — idempotente no sentido
de não duplicar registros de run; cada refresh insere novas projeções (o
histórico projetado é rastreável por data de geração).
"""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.infrastructure.database.models import AnalysisRun, Base, Forecast
from ribeira_intelligence.infrastructure.database.session import get_session_factory
from ribeira_intelligence.workflows.refresh_forecasts import run_forecasts_refresh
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
        forecasts = (await session.execute(select(func.count()).select_from(Forecast))).scalar_one()
        runs = (await session.execute(select(func.count()).select_from(AnalysisRun))).scalar_one()
    return forecasts, runs


async def test_refresh_forecasts_grava_projecoes_e_run(sqlite_engine):
    result = await run_forecasts_refresh(
        client=TourismFakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602"]
    )
    assert result["status"] == "completed"
    # 3 indicadores padrão (população, PIB, PIB per capita) x 1 município.
    assert len(result["forecasts"]) == 3
    assert all(f["status"] == "completed" for f in result["forecasts"])
    forecasts, runs = await _counts(sqlite_engine)
    assert forecasts == 3
    assert runs == 3  # um AnalysisRun por indicador gerado


async def test_refresh_forecasts_registra_run_a_cada_execucao(sqlite_engine):
    await run_forecasts_refresh(
        client=TourismFakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602"]
    )
    await run_forecasts_refresh(
        client=TourismFakeDataHubClient(), engine=sqlite_engine, ibge_codes=["3542602"]
    )
    forecasts, runs = await _counts(sqlite_engine)
    assert forecasts == 6  # histórico: cada refresh insere novas projeções
    assert runs == 6  # 3 runs por refresh (um por indicador)
