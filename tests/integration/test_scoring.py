"""Testes de integração do Scoring Engine (Fase 6).

End-to-end via HTTP: catálogo, metodologia, cálculo ao vivo, persistência
(POST /calculate + idempotência) e Hub fora. Dados SINTÉTICOS (fixtures).
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.core.dependencies import get_data_hub_client
from ribeira_intelligence.infrastructure.database.models import Base, ScoreResult
from ribeira_intelligence.infrastructure.database.session import get_session_factory
from ribeira_intelligence.main import create_app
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


@pytest.fixture
def scoring_client(sqlite_engine):
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: ScoringFakeDataHubClient()
    app.state.db_engine = sqlite_engine
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


async def _score_count(engine):
    factory = get_session_factory(engine)
    async with factory() as session:
        return (await session.execute(select(func.count()).select_from(ScoreResult))).scalar_one()


def test_catalogo_lista_seis_indices(scoring_client):
    resp = scoring_client.get("/api/v1/scores/catalog")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["indices"]) == 6
    ids = {i["index_id"] for i in body["indices"]}
    assert ids == {
        "ribeira-economic-index",
        "ribeira-territorial-development-index",
        "ribeira-tourism-index",
        "ribeira-education-index",
        "ribeira-sustainability-index",
        "ribeira-business-index",
    }
    assert body["reference_region"]["municipalities"] == 22
    for entry in body["indices"]:
        assert abs(sum(c["weight"] for c in entry["components"]) - 1.0) < 1e-9
        assert entry["min_coverage"] == 0.6


def test_metodologia_economico_documenta_pesos_experimentais(scoring_client):
    resp = scoring_client.get("/api/v1/scores/ribeira-economic-index/methodology")
    assert resp.status_code == 200
    body = resp.json()
    assert body["methodology_version"] == "2026-12-05-v1"
    assert "EXPERIMENTAIS" in body["weights_experimental"]
    assert "min-max" in body["normalization"]
    assert len(body["components"]) == 3


def test_metodologia_indice_desconhecido_404(scoring_client):
    resp = scoring_client.get("/api/v1/scores/indice-inexistente/methodology")
    assert resp.status_code == 404


def test_todos_os_indices_registro(scoring_client):
    resp = scoring_client.get("/api/v1/scores/3542602")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["indices"]) == 6
    by_id = {i["index_id"]: i for i in body["indices"]}
    # Calculáveis com os dados sintéticos: econômico, territorial e turismo.
    for index_id in (
        "ribeira-economic-index",
        "ribeira-territorial-development-index",
        "ribeira-tourism-index",
    ):
        item = by_id[index_id]
        assert item["status"] == "available", index_id
        assert item["score"] is not None and 0.0 <= item["score"] <= 100.0
        assert item["coverage"] >= 0.6
    # Sem fonte no catálogo: sempre indisponíveis, score null, cobertura 0.
    for index_id in (
        "ribeira-education-index",
        "ribeira-sustainability-index",
        "ribeira-business-index",
    ):
        item = by_id[index_id]
        assert item["status"] == "unavailable", index_id
        assert item["score"] is None
        assert item["coverage"] == 0.0
        assert item["unavailable"], index_id


def test_indice_economico_contribuicoes_somam_o_score(scoring_client):
    resp = scoring_client.get("/api/v1/scores/3542602/ribeira-economic-index")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "available"
    contributions = [
        c["contribution_points"] for c in body["components"] if c["contribution_points"] is not None
    ]
    assert abs(sum(contributions) - body["score"]) < 0.05
    for component in body["components"]:
        assert component["normalized_value"] is not None
        assert 0.0 <= component["normalized_value"] <= 1.0
        assert component["reference_values_count"] >= 3


def test_indice_turismo_usa_prestadores_por_mil_habitantes(scoring_client):
    resp = scoring_client.get("/api/v1/scores/3542602/ribeira-tourism-index")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "available"
    total = next(c for c in body["components"] if c["indicator"] == "registered_tourism_providers_per_1000")
    assert total["kind"] == "derived"
    assert total["raw_value"] is not None and total["raw_value"] > 0


def test_indice_educacao_indisponivel_com_fontes_necessarias(scoring_client):
    resp = scoring_client.get("/api/v1/scores/3542602/ribeira-education-index")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "unavailable"
    assert body["score"] is None
    assert any("INEP" in s for u in body["unavailable"] for s in u["required_sources"])
    assert any("abaixo do mínimo" in limit for limit in body["limitations"])


def test_score_ibge_invalido_422_e_indice_desconhecido_404(scoring_client):
    assert scoring_client.get("/api/v1/scores/123").status_code == 422
    assert scoring_client.get("/api/v1/scores/3542602/indice-inexistente").status_code == 404


async def test_post_calculate_persiste_e_idempotente(scoring_client, sqlite_engine):
    resp = scoring_client.post(
        "/api/v1/scores/calculate",
        json={"municipalities": ["3542602"], "index_ids": ["ribeira-economic-index"]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "completed"
    assert body["calculated"] == ["3542602:ribeira-economic-index"]
    # Segunda execução não duplica (upsert por município+índice).
    resp2 = scoring_client.post(
        "/api/v1/scores/calculate",
        json={"municipalities": ["3542602"], "index_ids": ["ribeira-economic-index"]},
    )
    assert resp2.status_code == 200
    assert await _score_count(sqlite_engine) == 1


def test_post_calculate_todos_os_indices_registro(scoring_client):
    resp = scoring_client.post("/api/v1/scores/calculate", json={"municipalities": ["3542602"]})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["calculated"]) == 3  # econômico, territorial, turismo
    assert len(body["unavailable"]) == 3  # educação, sustentabilidade, empresas


def test_post_calculate_indice_desconhecido_404(scoring_client):
    resp = scoring_client.post(
        "/api/v1/scores/calculate",
        json={"municipalities": ["3542602"], "index_ids": ["indice-inexistente"]},
    )
    assert resp.status_code == 404
