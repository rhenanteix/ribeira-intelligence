"""Testes de integração do Reports Engine (Fase 7) — via HTTP.

Dados SINTÉTICOS (fixtures). A geração é assíncrona (BackgroundTasks): o teste
aguarda o status virar completed/failed antes de ler o conteúdo.
"""

import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.core.dependencies import get_data_hub_client
from ribeira_intelligence.infrastructure.database.models import Base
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
def reports_client(sqlite_engine):
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: TourismFakeDataHubClient()
    app.state.db_engine = sqlite_engine
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _wait_completed(client, report_id, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/v1/reports/{report_id}/status")
        assert resp.status_code == 200
        if resp.json()["status"] in {"completed", "failed"}:
            return resp.json()
        time.sleep(0.05)
    raise AssertionError(f"Relatório {report_id} não terminou em {timeout}s")


def test_list_templates_tem_os_10_tipos(reports_client):
    resp = reports_client.get("/api/v1/reports/templates")
    assert resp.status_code == 200
    templates = resp.json()
    assert len(templates) == 10
    ids = {t["template_id"] for t in templates}
    assert ids == {
        "diagnostico-municipal",
        "panorama-economico",
        "panorama-turistico",
        "panorama-empresarial",
        "panorama-educacional",
        "panorama-ambiental",
        "comparativo-regional",
        "oportunidades",
        "maturidade-digital",
        "executivo-institucional",
    }
    lacunas = {t["template_id"] for t in templates if not t["requires_data"]}
    assert "panorama-educacional" in lacunas
    assert "panorama-ambiental" in lacunas


def test_generate_diagnostico_municipal_completo(reports_client):
    resp = reports_client.post(
        "/api/v1/reports/generate",
        json={"template_id": "diagnostico-municipal", "municipality_code": "3542602"},
    )
    assert resp.status_code == 200
    report_id = resp.json()["id"]
    assert resp.json()["status"] in {"pending", "processing", "completed"}

    status = _wait_completed(reports_client, report_id)
    assert status["status"] == "completed"

    detail = reports_client.get(f"/api/v1/reports/{report_id}")
    assert detail.status_code == 200
    body = detail.json()
    content = body["content"]
    assert content is not None
    assert "executive_summary" in content
    assert content["municipality_code"] == "3542602"
    assert content["coverage"] is not None and 0 < content["coverage"] <= 1
    assert content["methodology"]
    assert content["sources"]
    section_ids = {s["id"] for s in content["sections"]}
    assert {"demografia", "economia", "turismo"} <= section_ids
    # Série histórica presente e marcada como observada.
    economia = next(s for s in content["sections"] if s["id"] == "economia")
    assert economia["series"].get("municipality_gdp")
    assert all(p["kind"] == "observed" for p in economia["series"]["municipality_gdp"])
    # Resumo executivo menciona os números reais (sintéticos).
    assert "60000" in content["executive_summary"] or "60.000" in content["executive_summary"]


def test_generate_panorama_educacional_e_relatorio_de_lacunas(reports_client):
    resp = reports_client.post(
        "/api/v1/reports/generate",
        json={"template_id": "panorama-educacional", "municipality_code": "3542602"},
    )
    assert resp.status_code == 200
    report_id = resp.json()["id"]
    assert _wait_completed(reports_client, report_id)["status"] == "completed"

    content = reports_client.get(f"/api/v1/reports/{report_id}").json()["content"]
    assert content["coverage"] == 0
    section = content["sections"][0]
    assert section["status"] == "unavailable"
    assert all(row["value"] is None for row in section["indicators"])
    assert "Sem dados" in content["executive_summary"]
    assert any("INEP" in lim for lim in content["limitations"])


def test_generate_comparativo_regional(reports_client):
    resp = reports_client.post(
        "/api/v1/reports/generate",
        json={"template_id": "comparativo-regional"},
    )
    assert resp.status_code == 200
    report_id = resp.json()["id"]
    assert _wait_completed(reports_client, report_id)["status"] == "completed"

    content = reports_client.get(f"/api/v1/reports/{report_id}").json()["content"]
    section = content["sections"][0]
    assert section["id"] == "comparativo"
    assert len(section["rows"]) == 22  # Vale do Ribeira, lista explícita
    registro = next(r for r in section["rows"] if r["ibge_code"] == "3542602")
    assert registro["population"] == 60000
    assert registro["status"] in {"available", "partial"}
    sem_dados = [r for r in section["rows"] if r["status"] == "unavailable"]
    assert sem_dados, "municípios sem dado sintético devem aparecer como indisponíveis, não sumir"


def test_download_retorna_json_com_content_disposition(reports_client):
    resp = reports_client.post(
        "/api/v1/reports/generate",
        json={"template_id": "panorama-economico", "municipality_code": "3542602"},
    )
    report_id = resp.json()["id"]
    _wait_completed(reports_client, report_id)

    download = reports_client.get(f"/api/v1/reports/{report_id}/download")
    assert download.status_code == 200
    assert "attachment" in download.headers.get("content-disposition", "")
    assert download.headers.get("x-report-format") == "json"
    assert download.json()["template_id"] == "panorama-economico"


def test_generate_template_desconhecido_e_sem_municipio_422(reports_client):
    resp = reports_client.post(
        "/api/v1/reports/generate", json={"template_id": "nao-existe", "municipality_code": "3542602"}
    )
    assert resp.status_code == 422
    resp = reports_client.post(
        "/api/v1/reports/generate", json={"template_id": "panorama-economico"}
    )
    assert resp.status_code == 422
    resp = reports_client.post(
        "/api/v1/reports/generate",
        json={"template_id": "panorama-economico", "municipality_code": "123"},
    )
    assert resp.status_code == 422


def test_get_report_inexistente_404(reports_client):
    resp = reports_client.get("/api/v1/reports/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404
    resp = reports_client.get("/api/v1/reports/nao-e-uuid")
    assert resp.status_code == 422


def test_generate_hub_fora_marca_failed(sqlite_engine):
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: FakeDataHubClient(mode="unavailable")
    app.state.db_engine = sqlite_engine
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/reports/generate",
            json={"template_id": "diagnostico-municipal", "municipality_code": "3542602"},
        )
        assert resp.status_code == 200
        report_id = resp.json()["id"]
        status = _wait_completed(client, report_id)
    assert status["status"] == "failed"
    assert status["error"]
    app.dependency_overrides.clear()
