"""Testes unitários do Forecast Engine (Fase 7) — modelos puros, sem rede/banco.

Séries SINTÉTICAS, identificadas como tais (nunca dados reais).
"""

import pytest

from ribeira_intelligence.modules.forecasting.models import (
    Point,
    assess_eligibility,
    backtest,
    clean_points,
    fit_predict,
    forecast_series,
    future_periods,
    next_period,
    parse_period,
    select_best_method,
)


def _points(values, start_year=2020):
    return [Point(period=str(start_year + i), value=float(v)) for i, v in enumerate(values)]


# --- períodos ----------------------------------------------------------------


def test_parse_period_ano_e_mes():
    assert parse_period("2024") == (2024, 0)
    assert parse_period("2024-12") == (2024, 12)
    with pytest.raises(ValueError):
        parse_period("2024-13")
    with pytest.raises(ValueError):
        parse_period("24")


def test_next_period_ano_e_mes():
    assert next_period("2024") == "2025"
    assert next_period("2024-12") == "2025-01"
    assert next_period("2024-01") == "2024-02"
    assert future_periods("2024-11", 3) == ["2024-12", "2025-01", "2025-02"]


# --- limpeza -----------------------------------------------------------------


def test_clean_points_descarta_nulos_e_duplicados_sem_imputar():
    raw = [
        {"period": "2022", "value": 100},
        {"period": "2023", "value": None},
        {"period": "2023", "value": 110},
        {"period": "2024", "value": "não-numérico"},
        {"period": "2025", "value": 130},
        {"period": "invalido", "value": 140},
    ]
    points = clean_points(raw)
    assert [(p.period, p.value) for p in points] == [("2022", 100.0), ("2023", 110.0), ("2025", 130.0)]


# --- elegibilidade -----------------------------------------------------------


def test_elegibilidade_por_metodo():
    short = _points([1, 2, 3])
    assert assess_eligibility(short, "naive").eligible is True
    assert assess_eligibility(short, "exponential_smoothing").eligible is True
    assert assess_eligibility(short, "linear").eligible is False
    assert assess_eligibility(short, "moving_average").eligible is False
    assert assess_eligibility(_points([1]), "naive").eligible is False


def test_arima_sempre_inelegivel_com_series_atuais():
    long_series = _points(range(1, 16), start_year=2010)
    result = assess_eligibility(long_series, "arima")
    assert result.eligible is False
    assert "20" in (result.reason or "")


def test_serie_constante_nao_elege_linear():
    assert assess_eligibility(_points([5, 5, 5, 5]), "linear").eligible is False


# --- métodos -----------------------------------------------------------------


def test_linear_ajusta_serie_perfeita():
    # y = 2x + 10 (x = índice 0..)
    points = _points([10, 12, 14, 16, 18])
    predicted = fit_predict([p.value for p in points], "linear", 2)
    assert predicted[0].value == pytest.approx(20.0)
    assert predicted[1].value == pytest.approx(22.0)


def test_naive_repete_ultimo_valor():
    predicted = fit_predict([10, 12, 15], "naive", 2)
    assert [p.value for p in predicted] == [15.0, 15.0]


def test_moving_average_usa_janela():
    predicted = fit_predict([10, 20, 30, 40], "moving_average", 1)
    assert predicted[0].value == pytest.approx(30.0)  # média de 20, 30, 40


def test_exponential_smoothing_entre_primeiro_e_ultimo():
    predicted = fit_predict([10, 20, 30, 40], "exponential_smoothing", 1)
    assert 10 < predicted[0].value < 40


def test_intervalo_cresce_com_horizonte():
    predicted = fit_predict([10, 12, 14, 16, 18, 20], "linear", 3)
    widths = [p.upper - p.lower for p in predicted]
    assert widths[0] <= widths[1] <= widths[2]


# --- backtesting -------------------------------------------------------------


def test_backtest_serie_perfeita_tem_erro_zero():
    result = backtest([10, 12, 14, 16, 18], "linear", test_size=1)
    assert result is not None
    assert result.rmse == pytest.approx(0.0)
    assert result.mae == pytest.approx(0.0)


def test_backtest_mape_null_quando_real_e_zero():
    result = backtest([0, 10, 20, 30], "naive", test_size=1)
    # treino [0,10,20], teste [30]: naive prevê 20; MAPE sobre o teste (30) não é null...
    assert result is not None
    assert result.mape is not None
    # ...mas quando o real do teste é 0, MAPE é null:
    result_zero = backtest([10, 20, 30, 0], "naive", test_size=1)
    assert result_zero is not None
    assert result_zero.mape is None
    assert result_zero.rmse is not None


def test_select_best_escolhe_linear_em_serie_linear():
    selection = select_best_method([10, 12, 14, 16, 18, 20])
    assert selection["method"] == "linear"
    assert selection["naive_rmse"] is not None
    assert selection["improvement_vs_naive_pct"] is not None
    assert selection["improvement_vs_naive_pct"] > 0


# --- forecast_series (ponta a ponta, sem Hub) --------------------------------


def test_forecast_series_separa_observado_de_previsto():
    result = forecast_series(_points([58_000, 59_000, 60_000, 61_000, 62_000]), horizon=2)
    assert result["status"] == "completed"
    assert len(result["observed"]) == 5
    assert len(result["predicted"]) == 2
    assert result["predicted"][0]["period"] == "2025"
    assert all(p["kind"] == "predicted" for p in result["predicted"])
    assert result["backtest"] is not None


def test_forecast_series_metodo_forcado_inelegivel():
    result = forecast_series(_points([1, 2, 3]), horizon=2, method="linear")
    assert result["status"] == "ineligible"
    assert result["predicted"] == []
    assert "4" in (result["reason"] or "")


def test_forecast_series_arima_inelegivel():
    result = forecast_series(_points([1, 2, 3, 4, 5, 6]), horizon=2, method="arima")
    assert result["status"] == "ineligible"
    assert "ARIMA" in (result["reason"] or "")


def test_forecast_series_mensal():
    points = [Point(period=f"2024-{m:02d}", value=float(40 + m)) for m in range(1, 13)]
    result = forecast_series(points, horizon=2)
    assert result["status"] == "completed"
    assert result["predicted"][0]["period"] == "2025-01"
    assert result["predicted"][1]["period"] == "2025-02"


def test_forecast_series_serie_de_1_ponto_inelegivel():
    result = forecast_series(_points([100]), horizon=2)
    assert result["status"] == "ineligible"
    assert result["predicted"] == []
