"""Testes unitários do Scoring Engine (Fase 6) — matemática pura, sem rede/banco."""

import pytest

from ribeira_intelligence.modules.scoring import engine
from ribeira_intelligence.modules.scoring.catalog import (
    INDEX_CATALOG,
    MIN_COVERAGE,
    get_index,
    list_indices,
)


def test_normalize_minmax_higher_is_better():
    assert engine.normalize_value(50.0, [0.0, 50.0, 100.0], "higher_is_better") == 0.5
    assert engine.normalize_value(100.0, [0.0, 50.0, 100.0], "higher_is_better") == 1.0
    assert engine.normalize_value(0.0, [0.0, 50.0, 100.0], "higher_is_better") == 0.0


def test_normalize_minmax_lower_is_better_inverte():
    assert engine.normalize_value(0.0, [0.0, 50.0, 100.0], "lower_is_better") == 1.0
    assert engine.normalize_value(100.0, [0.0, 50.0, 100.0], "lower_is_better") == 0.0


def test_normalize_sem_variacao_ou_poucos_valores_retorna_none():
    assert engine.normalize_value(5.0, [5.0, 5.0, 5.0], "higher_is_better") is None
    assert engine.normalize_value(5.0, [5.0, 6.0], "higher_is_better") is None  # < 3 valores
    assert engine.normalize_value(5.0, [], "higher_is_better") is None


def test_normalize_direcao_desconhecida_levanta_erro():
    with pytest.raises(ValueError):
        engine.normalize_value(5.0, [1.0, 5.0, 9.0], "qualquer_direcao")


def test_compute_score_todos_disponiveis():
    result = engine.compute_score(
        [
            {"indicator": "a", "weight": 0.5, "normalized": 1.0},
            {"indicator": "b", "weight": 0.5, "normalized": 0.0},
        ]
    )
    assert result["status"] == "available"
    assert result["score"] == 50.0
    assert result["coverage"] == 1.0
    assert result["contributions"] == {"a": 50.0, "b": 0.0}


def test_compute_score_contribuicoes_somam_o_score():
    result = engine.compute_score(
        [
            {"indicator": "a", "weight": 0.5, "normalized": 0.8},
            {"indicator": "b", "weight": 0.3, "normalized": 0.4},
            {"indicator": "c", "weight": 0.2, "normalized": None},
        ]
    )
    assert result["status"] == "available"
    assert result["coverage"] == 0.8  # 0,5 + 0,3 de 1,0
    assert abs(sum(result["contributions"].values()) - result["score"]) < 0.01


def test_compute_score_cobertura_abaixo_do_minimo_nao_calcula():
    result = engine.compute_score(
        [
            {"indicator": "a", "weight": 0.5, "normalized": 1.0},
            {"indicator": "b", "weight": 0.5, "normalized": None},
        ]
    )
    assert result["status"] == "unavailable"
    assert result["reason"] == "insufficient_coverage"
    assert result["score"] is None
    assert result["coverage"] == 0.5
    assert result["coverage"] < MIN_COVERAGE


def test_compute_score_nada_disponivel():
    result = engine.compute_score(
        [
            {"indicator": "a", "weight": 0.5, "normalized": None},
            {"indicator": "b", "weight": 0.5, "normalized": None},
        ]
    )
    assert result["status"] == "unavailable"
    assert result["score"] is None
    assert result["coverage"] == 0.0


def test_catalogo_tem_seis_indices_e_pesos_somam_um():
    assert len(list_indices()) == 6
    for definition in list_indices():
        assert abs(sum(c.weight for c in definition.components) - 1.0) < 1e-9


def test_catalogo_indices_sem_fonte_sempre_indisponiveis_por_definicao():
    # Educação, sustentabilidade e empresas: nenhum componente existe no
    # catálogo real do Hub — o índice nasce indisponível por construção.
    from ribeira_intelligence.domain.indicators import REAL_INDICATOR_CODES

    for index_id in (
        "ribeira-education-index",
        "ribeira-sustainability-index",
        "ribeira-business-index",
    ):
        definition = get_index(index_id)
        assert definition is not None
        for component in definition.components:
            assert component.indicator not in REAL_INDICATOR_CODES


def test_catalogo_indices_calculaveis_usam_so_indicadores_reais_ou_derivados():
    from ribeira_intelligence.domain.indicators import REAL_INDICATOR_CODES

    for index_id in (
        "ribeira-economic-index",
        "ribeira-territorial-development-index",
        "ribeira-tourism-index",
    ):
        definition = get_index(index_id)
        for component in definition.components:
            if component.kind == "indicator":
                assert component.indicator in REAL_INDICATOR_CODES


def test_get_index_desconhecido_retorna_none():
    assert get_index("indice-que-nao-existe") is None
    assert "ribeira-economic-index" in INDEX_CATALOG
