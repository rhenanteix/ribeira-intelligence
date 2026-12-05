"""Testes unitários de Tourism Intelligence (Fase 3) — com fake do Hub (dados sintéticos)."""

import pytest

from ribeira_intelligence.core.exceptions import InvalidIbgeCode
from ribeira_intelligence.domain.indicators import (
    REAL_INDICATOR_CODES,
    TOURISM_INDICATORS,
    get_unavailable_meta,
)
from ribeira_intelligence.modules.tourism import service
from tests.conftest import TourismFakeDataHubClient


@pytest.fixture
def client():
    return TourismFakeDataHubClient()


async def test_catalogo_cadastur_real():
    for code in TOURISM_INDICATORS:
        assert code in REAL_INDICATOR_CODES
    # Demanda/perfil/sustentabilidade NÃO estão no catálogo.
    for code in ("visitor_count", "visitor_profile", "hotel_occupancy_rate", "tourism_sustainability"):
        assert get_unavailable_meta(code) is not None


async def test_overview_cadastur_real(client):
    result = await service.get_overview(client, "3542602")
    assert result.total_providers == 50.0
    assert result.providers_per_1000_residents == 0.83  # 50 / 60000 * 1000
    assert result.registered_providers_detail == 3
    by_indicator = {c.indicator: c for c in result.categories}
    assert by_indicator["registered_accommodation_providers"].share_percent == 20.0
    assert by_indicator["registered_food_service_providers"].share_percent == 50.0
    assert by_indicator["registered_travel_agencies"].share_percent == 10.0
    assert by_indicator["registered_accommodation_providers"].per_1000_residents == 0.17
    assert "hotel_occupancy_rate" in [u.code for u in result.unavailable]


async def test_overview_sem_cadastur_total_nulo_nunca_zero(client):
    result = await service.get_overview(client, "3514809")
    assert result.total_providers is None
    assert result.providers_per_1000_residents is None
    assert all(c.status == "unavailable" for c in result.categories)


async def test_demanda_nunca_inferida_da_oferta(client):
    result = await service.get_demand(client, "3542602")
    assert result.status == "unavailable"
    assert result.observed_demand is None
    assert result.digital_interest is None
    assert result.registered_flow is None
    codes = [u.code for u in result.unavailable]
    assert "visitor_count" in codes and "digital_interest" in codes
    assert "buscas" in result.methodology or "interesse digital" in result.methodology


async def test_sazonalidade_elegivel_serie_mensal(client):
    result = await service.get_seasonality(client, "3542602")
    assert result.status == "available"
    assert result.analysis is not None
    assert result.analysis.observations == 12
    assert result.peak_period == "2024-12"
    assert result.trough_period == "2024-01"


async def test_sazonalidade_inelegivel_serie_anual(client):
    result = await service.get_seasonality(client, "3514809")
    assert result.status == "unavailable"
    assert result.analysis is None
    assert any("12" in lim for lim in result.limitations)


async def test_perfil_visitante_indisponivel(client):
    result = await service.get_visitor_profile(client, "3542602")
    assert result.status == "unavailable"
    codes = [u.code for u in result.unavailable]
    assert "visitor_profile" in codes and "visitor_spending" in codes


async def test_hospedagem_sem_capacidade_nem_ocupacao(client):
    result = await service.get_accommodation(client, "3542602")
    assert result.providers == 10.0
    assert result.share_percent == 20.0
    codes = [u.code for u in result.unavailable]
    assert "accommodation_capacity" in codes and "hotel_occupancy_rate" in codes


async def test_oportunidades_densidade_baixa(client):
    result = await service.get_opportunities(client, "3542602")
    assert len(result.opportunities) == 1
    assert result.opportunities[0].id == "densidade-oferta-baixa"
    assert result.opportunities[0].priority in ("low", "medium")


async def test_oportunidades_sem_dados_sem_hipotese(client):
    result = await service.get_opportunities(client, "3514809")
    assert result.opportunities == []
    assert any("evidências" in lim for lim in result.limitations)


async def test_sustentabilidade_indisponivel(client):
    result = await service.get_sustainability(client, "3542602")
    assert result.status == "unavailable"
    assert "tourism_sustainability" in [u.code for u in result.unavailable]


async def test_ibge_invalido(client):
    with pytest.raises(InvalidIbgeCode):
        await service.get_overview(client, "123")
