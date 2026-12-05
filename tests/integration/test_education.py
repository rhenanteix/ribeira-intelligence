"""Testes de integração de Education Intelligence (Fase 5) — via API, fake do Hub."""



def test_overview_educacao(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/education/3542602/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "unavailable"
    assert body["education_coverage"] == 0.0
    assert body["population"]["value"] == 60000
    assert len(body["unavailable"]) == 9
    assert body["rota_universitaria"]["status"] == "planned"
    assert "INEP (Censo Escolar)" in body["priority_sources"]


def test_instituicoes_cursos_oportunidades(tourism_test_client):
    inst = tourism_test_client.get("/api/v1/education/3542602/institutions")
    assert inst.status_code == 200
    assert inst.json()["status"] == "unavailable"
    assert {u["code"] for u in inst.json()["unavailable"]} == {"institutions_count", "courses_offered"}

    courses = tourism_test_client.get("/api/v1/education/3542602/courses")
    assert courses.status_code == 200
    assert courses.json()["status"] == "unavailable"

    opps = tourism_test_client.get("/api/v1/education/3542602/opportunities")
    assert opps.status_code == 200
    assert opps.json()["opportunities"] == []


def test_skills_gap_dois_lados_indisponiveis(tourism_test_client):
    resp = tourism_test_client.get("/api/v1/education/3542602/skills-gap")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "unavailable"
    assert body["supply_side"]["status"] == "unavailable"
    assert body["supply_side"]["indicators"] is None
    assert body["demand_side"]["status"] == "unavailable"
    assert body["demand_side"]["indicators"] is None
    assert "formal_employment" in [u["code"] for u in body["unavailable"]]


def test_educacao_ibge_invalido(tourism_test_client):
    for suffix in ("overview", "institutions", "courses", "opportunities", "skills-gap"):
        assert tourism_test_client.get(f"/api/v1/education/123/{suffix}").status_code == 422


def test_educacao_hub_fora(tourism_test_client, tourism_fake_client):
    tourism_fake_client.mode = "unavailable"
    resp = tourism_test_client.get("/api/v1/education/3542602/overview")
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "data_hub_unavailable"
    # Seções sem chamada ao Hub continuam respondendo como indisponíveis.
    assert tourism_test_client.get("/api/v1/education/3542602/skills-gap").status_code == 200
