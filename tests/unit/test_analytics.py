"""Testes unitários do Analytics Engine (funções puras, sem rede nem banco)."""

import math

import pytest

from ribeira_intelligence.modules.analytics import (
    absolute_change,
    analyze_series,
    cagr,
    clean_series,
    cumulative_growth,
    describe,
    moving_average,
    normalize_minmax,
    outliers_iqr,
    pearson,
    percent_change,
    spearman,
    trend_direction,
    zscores,
)


def test_describe_basico():
    stats = describe([1, 2, 3, 4, 5])
    assert stats["count"] == 5
    assert stats["mean"] == 3.0
    assert stats["median"] == 3.0
    assert stats["min"] == 1 and stats["max"] == 5
    assert stats["p25"] == 2.0 and stats["p75"] == 4.0
    assert math.isclose(stats["std"], math.sqrt(2.0))


def test_describe_vazio_nunca_inventa():
    stats = describe([])
    assert stats["count"] == 0
    assert stats["mean"] is None and stats["median"] is None


def test_percent_change_divisao_por_zero_vira_none():
    assert percent_change(0, 100) is None
    assert percent_change(None, 100) is None
    assert percent_change(100, 150) == 50.0
    assert absolute_change(100, 150) == 50
    assert cumulative_growth(100, 150) == 0.5


def test_cagr():
    assert cagr(100, 121, 2) == pytest.approx(0.10)
    assert cagr(100, 100, 5) == 0.0
    assert cagr(0, 100, 2) is None  # base zero/negativa: sem CAGR
    assert cagr(-10, 100, 2) is None
    assert cagr(100, 0, 2) is None
    assert cagr(100, 121, 0) is None


def test_moving_average_sem_inventar_inicio():
    assert moving_average([1, 2, 3, 4], window=3) == [None, None, 2.0, 3.0]
    assert moving_average([1, 2], window=3) == [None, None]
    with pytest.raises(ValueError):
        moving_average([1, 2], window=0)


def test_normalizacao_minmax_e_zscore_constante():
    assert normalize_minmax([10, 20, 30]) == [0.0, 0.5, 1.0]
    assert normalize_minmax([5, 5, 5]) is None  # sem variação: sem normalização
    assert zscores([5, 5, 5]) is None
    zs = zscores([1, 2, 3])
    assert zs is not None and zs[1] == pytest.approx(0.0)


def test_outliers_iqr():
    assert outliers_iqr([1, 2, 3, 4, 5, 6, 7, 100]) == [7]
    assert outliers_iqr([1, 2, 3]) == []  # amostra insuficiente


def test_correlacao_sem_causalidade():
    assert pearson([1, 2, 3], [1, 2, 3]) == pytest.approx(1.0)
    assert pearson([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)
    assert pearson([1, 1, 1], [1, 2, 3]) is None  # variância zero
    assert pearson([1], [1]) is None
    assert spearman([1, 2, 3], [10, 20, 30]) == pytest.approx(1.0)
    # Empates: Spearman ainda funciona.
    assert spearman([1, 2, 2, 3], [1, 2, 3, 4]) == pytest.approx(0.9486832980505138)


def test_tendencia():
    assert trend_direction([("2020", 1.0), ("2021", 2.0), ("2022", 3.0)])["direction"] == "crescente"
    assert trend_direction([("2020", 3.0), ("2021", 2.0), ("2022", 1.0)])["direction"] == "decrescente"
    assert trend_direction([("2020", 5.0), ("2021", 5.0), ("2022", 5.0)])["direction"] == "estável"
    assert trend_direction([("2020", 5.0)])["direction"] == "insufficient_data"


def test_clean_series_descarta_nulos_e_ordena():
    points = [("2024", 3.0), ("2022", None), ("2023", 2.0)]
    assert clean_series(points) == [("2023", 2.0), ("2024", 3.0)]


def test_analyze_series_completa():
    result = analyze_series(
        "municipality_gdp",
        [("2020", 100.0), ("2021", 110.0), ("2022", 121.0)],
        unit="BRL",
    )
    assert result["observations"] == 3
    assert result["missing_points"] == 0
    assert result["cagr"] == pytest.approx(0.10)
    assert result["percent_change"] == pytest.approx(21.0)
    assert result["trend"]["direction"] == "crescente"
    assert any("nominais" in limit for limit in result["limitations"])
    assert result["methodology"]


def test_analyze_series_com_nulos_e_insuficiente():
    result = analyze_series("population_estimate", [("2022", None), ("2023", 50000.0)])
    assert result["observations"] == 1
    assert result["missing_points"] == 1
    assert result["cagr"] is None
    assert result["trend"]["direction"] == "insufficient_data"
    assert any("sem imputação" in limit for limit in result["limitations"])


def test_analyze_series_com_lacuna():
    result = analyze_series("population_estimate", [("2020", 1.0), ("2022", 3.0)])
    assert any("lacunas" in limit for limit in result["limitations"])
