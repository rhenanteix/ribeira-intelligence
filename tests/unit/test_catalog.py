"""Testes do catálogo real de indicadores e da definição da região."""

from ribeira_intelligence.domain.indicators import (
    ECONOMIC_INDICATORS,
    NUMERIC_INDICATOR_CODES,
    REAL_INDICATOR_CODES,
    UNAVAILABLE_INDICATOR_CODES,
    get_indicator_meta,
    get_unavailable_meta,
)
from ribeira_intelligence.modules.territorial.regions import (
    REGIONS,
    get_region,
    region_codes,
)


def test_catalogo_tem_19_indicadores_reais():
    # 19 datasets em data-hub-ribeira/src/ribeira_data_hub/catalog/datasets.py.
    assert len(REAL_INDICATOR_CODES) == 19
    assert "municipality_gdp" in REAL_INDICATOR_CODES
    assert "population_estimate" in REAL_INDICATOR_CODES
    assert "formal_employment" not in REAL_INDICATOR_CODES
    assert "municipality_gdp" in NUMERIC_INDICATOR_CODES
    assert "municipality_geometries" not in NUMERIC_INDICATOR_CODES


def test_indicadores_economicos_sao_reais():
    for code in ECONOMIC_INDICATORS:
        assert code in REAL_INDICATOR_CODES
        assert get_indicator_meta(code)["source"] == "IBGE"


def test_indicadores_indisponiveis_tem_fontes_necessarias():
    assert "formal_employment" in UNAVAILABLE_INDICATOR_CODES
    meta = get_unavailable_meta("formal_employment")
    assert meta is not None
    assert "CAGED" in meta["required_sources"]
    assert get_indicator_meta("formal_employment") is None


def test_vale_do_ribeira_lista_explicita():
    region = get_region("vale-do-ribeira")
    assert region is not None
    codes = region_codes("vale-do-ribeira")
    assert len(codes) == 22  # o cabeçalho do Hub diz 23, mas só 22 estão listados
    assert len(set(codes)) == 22
    assert all(len(code) == 7 and code.isdigit() for code in codes)
    assert "3542602" in codes and "3514809" in codes
    assert get_region("inexistente") is None
    assert region_codes("inexistente") == []
    assert REGIONS["vale-do-ribeira"]["municipalities"][0]["name"] == "Apiaí"
