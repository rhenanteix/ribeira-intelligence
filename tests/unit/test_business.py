"""Testes unitários de Business Intelligence (Fase 3) — com fake do Hub (dados sintéticos)."""

import pytest

from ribeira_intelligence.core.exceptions import InvalidIbgeCode
from ribeira_intelligence.modules.business import service
from tests.conftest import TourismFakeDataHubClient


@pytest.fixture
def client():
    return TourismFakeDataHubClient()


async def test_overview_reusa_vab_e_hhi(client):
    result = await service.get_overview(client, "3542602")
    assert result.hhi is not None and result.hhi > 2500
    assert result.gdp == 1_210_000_000.0
    codes = [u.code for u in result.unavailable]
    assert "number_of_businesses" in codes
    assert "digital_maturity_index" in codes
    assert "formalization_rate" in codes


async def test_segments_e_proxy_de_vab_nao_cnae(client):
    result = await service.get_segments(client, "3542602")
    assert len(result.sector_shares) == 4
    assert any("CNAE" in lim for lim in result.limitations)
    assert "cnae_distribution" in [u.code for u in result.unavailable]


async def test_maturidade_digital_indisponivel(client):
    result = await service.get_digital_maturity(client, "3542602")
    assert result.status == "unavailable"
    codes = [u.code for u in result.unavailable]
    assert "digital_maturity_index" in codes and "digital_presence" in codes
    assert any("Readiness" in lim for lim in result.limitations)


async def test_market_gaps_concentracao_setorial(client):
    result = await service.get_market_gaps(client, "3542602")
    ids = [g.id for g in result.gaps]
    assert "mercado-concentrado" in ids
    gap = next(g for g in result.gaps if g.id == "mercado-concentrado")
    assert gap.priority == "medium"
    # Hospedagem existe (10 prestadores): não há gap de hospedagem ausente.
    assert "hospedagem-ausente" not in ids


async def test_market_gaps_sem_hospedagem_quando_zero(monkeypatch, client):
    # Eldorado não tem Cadastur no fake: sem evidência de oferta, sem gap de hospedagem.
    result = await service.get_market_gaps(client, "3514809")
    assert "hospedagem-ausente" not in [g.id for g in result.gaps]


async def test_training_needs_indisponivel(client):
    result = await service.get_training_needs(client, "3542602")
    assert result.status == "unavailable"
    codes = [u.code for u in result.unavailable]
    assert "training_needs_index" in codes and "formal_employment" in codes


async def test_ibge_invalido(client):
    with pytest.raises(InvalidIbgeCode):
        await service.get_overview(client, "123")
