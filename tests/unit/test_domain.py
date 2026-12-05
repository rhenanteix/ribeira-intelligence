"""Testes de entidades e normalização (regras duras da Fase 1)."""

import pytest

from ribeira_intelligence.core.exceptions import InvalidIbgeCode
from ribeira_intelligence.domain.entities import Indicator, validate_ibge_code
from ribeira_intelligence.modules.normalize import (
    extract_list,
    parse_indicator,
    parse_municipality,
)


def test_ibge_valido_7_digitos():
    assert validate_ibge_code("3542602") == "3542602"


@pytest.mark.parametrize("invalido", ["354260", "35426022", "35426a2", "", " 3542602", "35426-2"])
def test_ibge_invalido_levanta_erro(invalido):
    with pytest.raises(InvalidIbgeCode):
        validate_ibge_code(invalido)


def test_indicador_sem_valor_nunca_vira_zero():
    ind = Indicator(code="hotel_occupancy_rate", municipality_code="3542602", value=None)
    assert ind.value is None
    assert ind.status == "unavailable"
    assert ind.reason == "insufficient_source_data"


def test_extract_list_aceita_lista_nua_e_envelope():
    assert extract_list([{"a": 1}]) == [{"a": 1}]
    assert extract_list({"items": [{"a": 1}]}) == [{"a": 1}]
    assert extract_list({"municipalities": [{"a": 1}]}) == [{"a": 1}]
    assert extract_list({"nada": 1}) == [{"nada": 1}]
    assert extract_list(None) == []


def test_parse_municipality_tolerante_a_nomes_de_campo():
    parsed = parse_municipality({"code": "3542602", "nome": "Registro", "uf": "SP"})
    assert parsed["ibge_code"] == "3542602"
    assert parsed["name"] == "Registro"


def test_parse_indicator_sem_valor_marca_unavailable():
    parsed = parse_indicator({"indicator": "hotel_occupancy_rate", "value": None}, "3542602")
    assert parsed["value"] is None
    assert parsed["status"] == "unavailable"
    assert parsed["reason"] == "insufficient_source_data"
