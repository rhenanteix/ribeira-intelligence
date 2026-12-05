"""Testes de integração dos Insights e Oportunidades (Fase 4).

End-to-end via HTTP: geração (POST), leitura (GET), filtros, deduplicação,
versionamento, expiração, Hub fora e API key. Dados SINTÉTICOS (fixtures).
"""

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.core.dependencies import get_data_hub_client
from ribeira_intelligence.infrastructure.database.models import (
    Base,
    Insight,
    OpportunityRecord,
)
from ribeira_intelligence.infrastructure.database.session import get_session_factory
from ribeira_intelligence.main import create_app
from tests.conftest import FakeDataHubClient, TourismFakeDataHubClient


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
def insights_client(sqlite_engine):
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: TourismFakeDataHubClient()
    app.state.db_engine = sqlite_engine
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


async def _counts(engine):
    factory = get_session_factory(engine)
    async with factory() as session:
        insights = (await session.execute(select(func.count()).select_from(Insight))).scalar_one()
        active = (
            await session.execute(
                select(func.count()).select_from(Insight).where(Insight.status == "active")
            )
        ).scalar_one()
        opps = (await session.execute(select(func.count()).select_from(OpportunityRecord))).scalar_one()
        opp_active = (
            await session.execute(
                select(func.count()).select_from(OpportunityRecord).where(OpportunityRecord.status == "active")
            )
        ).scalar_one()
    return insights, active, opps, opp_active


def test_get_insights_vazio_antes_de_gerar(insights_client):
    resp = insights_client.get("/api/v1/insights")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 0
    assert body["note"] is not None
    assert "generate" in body["note"]


def test_post_generate_cria_insights_com_evidencias(insights_client, sqlite_engine):
    resp = insights_client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "completed"
    # Registro (sintético): 3 séries + 1 concentração + 1 oportunidade turística + 41 lacunas
    # (24 das Fases 1–4 + 9 educação + 8 ambiental, Fase 5).
    assert body["insights_generated"] == 46
    assert body["insights_superseded"] == 0
    assert body["insights_expired"] == 0

    listed = insights_client.get("/api/v1/insights", params={"municipality_code": "3542602"})
    assert listed.status_code == 200
    assert listed.json()["count"] == 46
    by_type = {}
    for item in listed.json()["items"]:
        by_type.setdefault(item["type"], []).append(item)
    assert len(by_type["significant_change"]) == 1
    assert by_type["significant_change"][0]["severity"] == "high"
    assert by_type["concentration"][0]["severity"] == "high"
    assert by_type["opportunity"][0]["rule_id"] == "tourism_growth_low_supply"
    assert len(by_type["information_gap"]) == 41
    # Todo insight carrega evidências e metodologia.
    for item in listed.json()["items"]:
        assert item["evidence"], item["rule_id"]
        assert item["methodology"]
        assert item["status"] == "active"
        assert item["expires_at"] is not None


def test_filtros_de_insights(insights_client):
    insights_client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]})
    economic = insights_client.get("/api/v1/insights", params={"category": "economic"})
    assert economic.json()["count"] == 7  # 2 séries + concentração + 4 lacunas econômicas
    high = insights_client.get("/api/v1/insights", params={"severity": "high"})
    assert high.json()["count"] == 2
    gaps = insights_client.get("/api/v1/insights", params={"type": "information_gap"})
    assert gaps.json()["count"] == 41
    education = insights_client.get("/api/v1/insights", params={"category": "education"})
    assert education.json()["count"] == 9  # lacunas educacionais (Fase 5)
    environmental = insights_client.get("/api/v1/insights", params={"category": "environmental"})
    assert environmental.json()["count"] == 8  # lacunas ambientais (Fase 5)


def test_get_insight_por_id_e_erros(insights_client):
    insights_client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]})
    first = insights_client.get("/api/v1/insights", params={"type": "concentration"}).json()["items"][0]
    got = insights_client.get(f"/api/v1/insights/{first['id']}")
    assert got.status_code == 200
    assert got.json()["rule_id"] == "sector_concentration"
    assert got.json()["version"] == 1

    assert insights_client.get(f"/api/v1/insights/{uuid.uuid4()}").status_code == 404
    assert insights_client.get("/api/v1/insights/nao-e-uuid").status_code == 422


def test_get_insights_por_municipio(insights_client):
    insights_client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]})
    resp = insights_client.get("/api/v1/insights/municipalities/3542602")
    assert resp.status_code == 200
    assert resp.json()["count"] == 46
    assert insights_client.get("/api/v1/insights/municipalities/123").status_code == 422


async def test_gerar_duas_vezes_nao_duplica(insights_client, sqlite_engine):
    insights_client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]})
    second = insights_client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]})
    assert second.status_code == 200
    assert second.json()["insights_generated"] == 0  # conteúdo igual: sem nova versão
    assert second.json()["insights_superseded"] == 0
    insights, active, _, _ = await _counts(sqlite_engine)
    assert insights == 46 and active == 46


async def test_conteudo_mudado_cria_nova_versao_e_supersede_antiga(insights_client, sqlite_engine):
    # Pré-semeia um insight ativo com a mesma chave natural, mas conteúdo antigo.
    factory = get_session_factory(sqlite_engine)
    async with factory() as session:
        session.add(
            Insight(
                ibge_code="3542602",
                category="economic",
                type="significant_change",
                rule_id="series_significant_change",
                rule_version="2026-12-05-v1",
                version=1,
                title="Título antigo (sintético)",
                description="Descrição antiga (sintética).",
                severity="high",
                indicator_id="municipality_gdp",
                reference_period="2024",
                evidence=[],
                methodology="teste",
                limitations=[],
                status="active",
            )
        )
        await session.commit()

    resp = insights_client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]})
    assert resp.json()["insights_superseded"] == 1
    old = insights_client.get("/api/v1/insights", params={"status": "superseded"}).json()
    assert old["count"] == 1
    assert old["items"][0]["title"] == "Título antigo (sintético)"
    active = insights_client.get(
        "/api/v1/insights", params={"type": "significant_change"}
    ).json()["items"][0]
    assert active["version"] == 2
    assert active["status"] == "active"


async def test_insight_condicao_sumiu_expira(insights_client, sqlite_engine):
    factory = get_session_factory(sqlite_engine)
    async with factory() as session:
        session.add(
            Insight(
                ibge_code="3542602",
                category="economic",
                type="growth",
                rule_id="series_growth_decline",
                rule_version="2026-12-05-v1",
                version=1,
                title="Crescimento antigo de indicador fora do pacote (sintético)",
                description="Regra que não dispara mais.",
                severity="medium",
                indicator_id="census_population",
                reference_period="2022",
                evidence=[],
                methodology="teste",
                limitations=[],
                status="active",
            )
        )
        await session.commit()

    resp = insights_client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]})
    assert resp.json()["insights_expired"] == 1
    expired = insights_client.get("/api/v1/insights", params={"status": "expired"}).json()
    assert expired["count"] == 1
    assert expired["items"][0]["indicator_id"] == "census_population"


def test_generate_com_hub_fora_da_502(sqlite_engine):
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: FakeDataHubClient(mode="unavailable")
    app.state.db_engine = sqlite_engine
    with TestClient(app) as client:
        resp = client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]})
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "data_hub_unavailable"


def test_generate_ibge_invalido_da_422(insights_client):
    resp = insights_client.post("/api/v1/insights/generate", json={"municipalities": ["123"]})
    assert resp.status_code == 422


def test_generate_exige_api_key_quando_configurada(insights_client, monkeypatch):
    import ribeira_intelligence.core.security as security

    monkeypatch.setattr(
        security, "get_settings", lambda: SimpleNamespace(api_key="segredo", rate_limit_per_minute=300)
    )
    assert insights_client.post("/api/v1/insights/generate", json={"municipalities": ["3542602"]}).status_code == 401
    ok = insights_client.post(
        "/api/v1/insights/generate",
        json={"municipalities": ["3542602"]},
        headers={"X-API-Key": "segredo"},
    )
    assert ok.status_code == 200


# --- Oportunidades ------------------------------------------------------------


def test_post_generate_opportunities(insights_client):
    resp = insights_client.post("/api/v1/opportunities/generate", json={"municipalities": ["3542602"]})
    assert resp.status_code == 200
    body = resp.json()
    # diversificação setorial + densidade turística baixa + mercado concentrado + turismo-vetor.
    assert body["opportunities_generated"] == 4

    listed = insights_client.get("/api/v1/opportunities", params={"municipality_code": "3542602"})
    assert listed.status_code == 200
    assert listed.json()["count"] == 4
    by_rule = {item["rule_id"]: item for item in listed.json()["items"]}
    cross = by_rule["turismo-vetor-crescimento"]
    assert cross["category"] == "tourism"
    assert cross["priority"] == "medium"
    assert cross["recommendations"]
    assert cross["potentially_benefited_entities"]
    assert cross["criteria_used"]
    assert all(item["priority"] in ("low", "medium") for item in listed.json()["items"])
    # Categorias sem evidência aparecem como indisponíveis, não como oportunidades.
    unavailable_codes = {u["code"] for u in listed.json()["unavailable"]}
    assert {"education", "qualification", "digital_transformation", "infrastructure", "sustainability"} <= unavailable_codes


def test_opportunities_por_municipio_e_por_id(insights_client):
    insights_client.post("/api/v1/opportunities/generate", json={"municipalities": ["3542602"]})
    by_muni = insights_client.get("/api/v1/opportunities/municipalities/3542602")
    assert by_muni.json()["count"] == 4
    first = by_muni.json()["items"][0]
    got = insights_client.get(f"/api/v1/opportunities/{first['id']}")
    assert got.status_code == 200
    assert got.json()["rule_id"] == first["rule_id"]
    assert insights_client.get(f"/api/v1/opportunities/{uuid.uuid4()}").status_code == 404
    assert insights_client.get("/api/v1/opportunities/nao-e-uuid").status_code == 422


async def test_opportunities_gerar_duas_vezes_nao_duplica(insights_client, sqlite_engine):
    insights_client.post("/api/v1/opportunities/generate", json={"municipalities": ["3542602"]})
    second = insights_client.post("/api/v1/opportunities/generate", json={"municipalities": ["3542602"]})
    assert second.json()["opportunities_generated"] == 0
    _, _, opps, opp_active = await _counts(sqlite_engine)
    assert opps == 4 and opp_active == 4
