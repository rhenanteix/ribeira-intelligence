"""Testes unitários de Education Intelligence (Fase 5) — serviço, sem HTTP.

Dados SINTÉTICOS (fixtures). O ponto central: sem indicador educacional no
catálogo, tudo é indisponível com fontes — e o skills-gap nunca é estimado
a partir de um lado só.
"""

import pytest

from ribeira_intelligence.modules.education import service
from tests.conftest import FakeDataHubClient, TourismFakeDataHubClient


@pytest.fixture
def client():
    return TourismFakeDataHubClient()


async def test_overview_educacao_indisponivel_com_contexto_populacional(client):
    resp = await service.get_overview(client, "3542602")
    assert resp.status == "unavailable"
    assert resp.education_coverage == 0.0
    # O único dado real é a população (contexto, não dado educacional).
    assert resp.population is not None
    assert resp.population.value == 60000
    assert resp.population.indicator == "population_estimate"
    codes = [u.code for u in resp.unavailable]
    assert codes == [
        "school_enrollment",
        "ideb",
        "higher_education_enrollment",
        "technical_courses",
        "institutions_count",
        "courses_offered",
        "teacher_count",
        "school_infrastructure",
        "literacy_rate",
    ]
    assert "INEP (Censo Escolar)" in resp.priority_sources
    assert resp.rota_universitaria["status"] == "planned"
    assert "agente-busca-vestibular" in resp.rota_universitaria["project"]
    assert any("INEP" in item for item in resp.limitations)


async def test_overview_educacao_sem_populacao(client):
    # Eldorado sintético não tem indicadores no fake base de turismo? Tem —
    # o fake econômico cobre 3514809; usa-se um cliente sem indicadores.
    class EmptyClient(TourismFakeDataHubClient):
        async def get_municipality_indicators(self, ibge_code, indicator=None, period=None):
            return []

    resp = await service.get_overview(EmptyClient(), "3542602")
    assert resp.status == "unavailable"
    assert resp.population is None
    assert resp.education_coverage == 0.0


async def test_instituicoes_e_cursos_indisponiveis(client):
    inst = await service.get_institutions(client, "3542602")
    assert inst.status == "unavailable"
    assert {u.code for u in inst.unavailable} == {"institutions_count", "courses_offered"}
    courses = await service.get_courses(client, "3542602")
    assert courses.status == "unavailable"
    assert "technical_courses" in [u.code for u in courses.unavailable]
    assert "higher_education_enrollment" in [u.code for u in courses.unavailable]


async def test_oportunidades_educacionais_vazias_sem_evidencia(client):
    resp = await service.get_opportunities(client, "3542602")
    assert resp.opportunities == []
    assert any("Rota Universitária" in item for item in resp.limitations)


async def test_skills_gap_exige_os_dois_lados(client):
    resp = await service.get_skills_gap(client, "3542602")
    assert resp.status == "unavailable"
    assert resp.supply_side["status"] == "unavailable"
    assert resp.supply_side["indicators"] is None
    assert resp.demand_side["status"] == "unavailable"
    assert resp.demand_side["indicators"] is None
    assert "CAGED" in resp.demand_side["required_sources"]
    codes = [u.code for u in resp.unavailable]
    assert "technical_courses" in codes
    assert "formal_employment" in codes
    assert "cnae_distribution" in codes


async def test_educacao_ibge_invalido(client):
    with pytest.raises(Exception):
        await service.get_overview(client, "123")


async def test_educacao_hub_fora_propaga_erro():
    client = FakeDataHubClient(mode="unavailable")
    with pytest.raises(Exception):
        await service.get_overview(client, "3542602")
