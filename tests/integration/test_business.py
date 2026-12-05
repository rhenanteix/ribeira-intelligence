"""Testes de integração de Business Intelligence e lacunas (Fase 3) — via API, fake do Hub."""


def test_overview_empresas(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/business/3542602/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert body["hhi"] is not None and body["hhi"] > 2500
    codes = [u["code"] for u in body["unavailable"]]
    assert "number_of_businesses" in codes
    assert "digital_maturity_index" in codes


def test_segments_empresas(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/business/3542602/segments")
    assert resp.status_code == 200
    assert len(resp.json()["sector_shares"]) == 4
    assert any("CNAE" in lim for lim in resp.json()["limitations"])


def test_maturidade_digital_indisponivel(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/business/3542602/digital-maturity")
    assert resp.status_code == 200
    assert resp.json()["status"] == "unavailable"


def test_market_gaps(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/business/3542602/market-gaps")
    assert resp.status_code == 200
    ids = [g["id"] for g in resp.json()["gaps"]]
    assert "mercado-concentrado" in ids


def test_oportunidades_empresas(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/business/3542602/opportunities")
    assert resp.status_code == 200
    assert resp.json()["gaps"]


def test_training_needs_indisponivel(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/business/3542602/training-needs")
    assert resp.status_code == 200
    assert resp.json()["status"] == "unavailable"


def test_empresas_ibge_invalido(tourism_test_client):
    assert tourism_test_client.get("/api/v1/business/123/overview").status_code == 422


def test_gaps_por_municipio(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/gaps/3542602")
    assert resp.status_code == 200
    body = resp.json()
    dims = {d["dimension"]: d for d in body["dimensions"]}
    assert set(dims) == {"tourism", "business", "economic", "education", "environmental"}
    assert dims["education"]["coverage"] == 0.0  # nenhum indicador educacional no catálogo (Fase 5)
    assert dims["environmental"]["coverage"] == 0.0  # nenhum indicador ambiental no catálogo (Fase 5)
    assert "INEP (Censo Escolar)" in dims["education"]["priority_sources"]
    assert "MapBiomas" in dims["environmental"]["priority_sources"]
    assert dims["tourism"]["coverage"] == 0.24  # 4 presentes de 17 (4 reais + 13 ausentes)
    assert dims["business"]["coverage"] == 0.0  # nenhum indicador empresarial no catálogo
    assert dims["economic"]["coverage"] == 0.6  # 6 presentes de 10 (6 reais + 4 de emprego)
    assert "Receita Federal (CNPJ)" in dims["business"]["priority_sources"]
    assert "CAGED" in dims["economic"]["priority_sources"]


def test_gaps_sem_dados_turismo(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/gaps/3514809")
    assert resp.status_code == 200
    dims = {d["dimension"]: d for d in resp.json()["dimensions"]}
    assert dims["tourism"]["coverage"] == 0.0
    assert dims["tourism"]["available"] == []


def test_gaps_ibge_invalido(tourism_test_client):
    assert tourism_test_client.get("/api/v1/gaps/123").status_code == 422
