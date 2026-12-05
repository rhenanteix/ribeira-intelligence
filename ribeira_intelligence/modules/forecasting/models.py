"""Forecast Engine — modelos de projeção (Fase 7, experimental).

Implementado em Python puro (``math``/``statistics``), sem dependência nova:
com as séries atuais (tipicamente 3 observações anuais) não há justificativa
para trazer statsmodels/scikit-learn — ARIMA exigiria série longa e teste de
estacionariedade, e ficaria inelegível de qualquer forma (ver
``assess_eligibility``).

Métodos (todos com intervalo de previsão aproximado, ~95%, a partir dos
resíduos do ajuste/backtest — documentado em ``docs/FORECAST_METHODOLOGY.md``):
- ``naive``: repete o último valor observado (modelo de referência).
- ``moving_average``: média móvel dos últimos ``window`` valores (padrão 3).
- ``linear``: regressão linear (mínimos quadrados) sobre o índice temporal.
- ``exponential_smoothing``: suavização exponencial simples (alpha 0,3).
- ``arima``: NÃO ajustado — só elegibilidade (mín. 20 observações +
  estacionariedade testável). Com as séries atuais, sempre inelegível.

Regras de honestidade, aplicadas em todo o módulo:
- Série insuficiente ou incompatível => inelegível, com motivo — nunca projeção.
- Backtesting sempre por corte temporal (treino = início da série, teste =
  fim), nunca aleatório; métricas MAE/RMSE/MAPE (MAPE null quando o real é 0).
- O método automático é o de menor RMSE no backtest; o ingênuo é sempre
  calculado como referência e o ganho sobre ele é reportado.
- Observado e previsto são sempre separados na resposta.
"""

from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass, field

MODEL_VERSION = "2026-12-05-v1"

# Elegibilidade mínima por método (nº de observações da série limpa).
MIN_OBS = {"naive": 2, "moving_average": 4, "linear": 4, "exponential_smoothing": 3}
ARIMA_MIN_OBS = 20
METHODS = ["naive", "moving_average", "linear", "exponential_smoothing", "arima"]
Z_95 = 1.96  # intervalo aproximado de 95% (normal)

_YEAR_RE = re.compile(r"^(\d{4})$")
_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")


@dataclass
class Point:
    """Um ponto observado: período (``YYYY`` ou ``YYYY-MM``) e valor."""

    period: str
    value: float


@dataclass
class PredictedPoint:
    period: str
    value: float | None
    lower: float | None = None
    upper: float | None = None
    kind: str = "predicted"  # sempre "predicted" — nunca misturar com observado


@dataclass
class BacktestResult:
    method: str
    train_size: int
    test_size: int
    mae: float | None
    rmse: float | None
    mape: float | None  # null quando algum real do teste é 0
    test_actual: list[float] = field(default_factory=list)
    test_predicted: list[float | None] = field(default_factory=list)


@dataclass
class Eligibility:
    eligible: bool
    method: str
    reason: str | None = None  # motivo da inelegibilidade (quando não elegível)
    observations: int = 0


def parse_period(period: str) -> tuple[int, int]:
    """Devolve (ano, mês) — mês 0 para período anual. Levanta ValueError se inválido."""
    m = _YEAR_RE.match(period)
    if m:
        return int(m.group(1)), 0
    m = _MONTH_RE.match(period)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if not 1 <= month <= 12:
            raise ValueError(f"Período inválido: {period!r}")
        return year, month
    raise ValueError(f"Período inválido: {period!r}. Esperado: YYYY ou YYYY-MM.")


def next_period(period: str, steps: int = 1) -> str:
    """Próximo período no mesmo formato (ano seguinte, ou mês seguinte)."""
    year, month = parse_period(period)
    if month == 0:
        return str(year + steps)
    total = (year * 12 + (month - 1)) + steps
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def future_periods(last_period: str, horizon: int) -> list[str]:
    return [next_period(last_period, step) for step in range(1, horizon + 1)]


def clean_points(raw: list[dict]) -> list[Point]:
    """Extrai pontos válidos de observações do Hub (``period``/``reference_period`` + ``value``).

    Pontos com valor null/não numérico ou período inválido são descartados e
    contados pelo chamador (``len(raw) - len(points)``). Sem imputação.
    """
    points: list[Point] = []
    seen: set[str] = set()
    for item in raw or []:
        period = str(item.get("period") or item.get("reference_period") or "")
        value = item.get("value")
        if value is None or isinstance(value, bool):
            continue
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(numeric):
            continue
        try:
            parse_period(period)
        except ValueError:
            continue
        if period in seen:  # período duplicado: fica o primeiro, sem somar
            continue
        seen.add(period)
        points.append(Point(period=period, value=numeric))
    points.sort(key=lambda p: parse_period(p.period))
    return points


def assess_eligibility(points: list[Point], method: str) -> Eligibility:
    """Verifica se a série é elegível para o método (mínimo de observações etc.)."""
    n = len(points)
    if method not in METHODS:
        return Eligibility(False, method, f"Método desconhecido: {method!r}.", n)
    if method == "arima":
        return Eligibility(
            False,
            method,
            f"ARIMA exige série com pelo menos {ARIMA_MIN_OBS} observações e "
            "estacionariedade testável; a série tem "
            f"{n} observação(ões) — inelegível. Sem série longa, ARIMA não é ajustado.",
            n,
        )
    minimum = MIN_OBS[method]
    if n < minimum:
        return Eligibility(
            False,
            method,
            f"Série com {n} observação(ões); o método {method!r} exige pelo menos {minimum}.",
            n,
        )
    if method == "linear" and len({p.value for p in points}) < 2:
        return Eligibility(
            False, method, "Série constante — regressão linear não tem variância para ajustar.", n
        )
    return Eligibility(True, method, None, n)


def _fit_linear(values: list[float]) -> tuple[float, float]:
    """OLS de y ~ a + b*x com x = 0..n-1. Devolve (intercepto, inclinação)."""
    n = len(values)
    x_mean = (n - 1) / 2
    y_mean = statistics.fmean(values)
    num = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    den = sum((i - x_mean) ** 2 for i in range(n))
    slope = num / den if den else 0.0
    return y_mean - slope * x_mean, slope


def _residual_sigma(values: list[float], fitted: list[float]) -> float:
    if len(values) < 3:
        return 0.0
    residuals = [v - f for v, f in zip(values, fitted)]
    return statistics.stdev(residuals)


def _interval(value: float, sigma: float, horizon_step: int) -> tuple[float, float]:
    """Intervalo aproximado: forecast ± 1,96 * sigma * sqrt(h). sigma 0 => intervalo degenerado."""
    half = Z_95 * sigma * math.sqrt(horizon_step)
    return value - half, value + half


def fit_predict(values: list[float], method: str, horizon: int, window: int = 3) -> list[PredictedPoint]:
    """Ajusta o método à série completa e projeta ``horizon`` passos à frente.

    Devolve pontos previstos com intervalo aproximado. Não valida elegibilidade
    (o chamador usa ``assess_eligibility`` antes).
    """
    n = len(values)
    last_period_index = n  # próximo índice temporal
    if method == "naive":
        base = values[-1]
        fitted = [values[-1]] * n
        sigma = _residual_sigma(values, [values[i - 1] if i else values[0] for i in range(n)])
        return [
            PredictedPoint(
                period="",
                value=base,
                lower=_interval(base, sigma, h + 1)[0],
                upper=_interval(base, sigma, h + 1)[1],
            )
            for h in range(horizon)
        ]
    if method == "moving_average":
        base = statistics.fmean(values[-window:])
        fitted = [statistics.fmean(values[max(0, i - window + 1) : i + 1]) for i in range(n)]
        sigma = _residual_sigma(values, fitted)
        return [
            PredictedPoint(
                period="",
                value=base,
                lower=_interval(base, sigma, h + 1)[0],
                upper=_interval(base, sigma, h + 1)[1],
            )
            for h in range(horizon)
        ]
    if method == "exponential_smoothing":
        alpha = 0.3
        level = values[0]
        fitted = [level]
        for v in values[1:]:
            level = alpha * v + (1 - alpha) * level
            fitted.append(level)
        base = level
        sigma = _residual_sigma(values, fitted)
        return [
            PredictedPoint(
                period="",
                value=base,
                lower=_interval(base, sigma, h + 1)[0],
                upper=_interval(base, sigma, h + 1)[1],
            )
            for h in range(horizon)
        ]
    # linear
    intercept, slope = _fit_linear(values)
    fitted = [intercept + slope * i for i in range(n)]
    sigma = _residual_sigma(values, fitted)
    return [
        PredictedPoint(
            period="",
            value=intercept + slope * (last_period_index + h),
            lower=_interval(intercept + slope * (last_period_index + h), sigma, h + 1)[0],
            upper=_interval(intercept + slope * (last_period_index + h), sigma, h + 1)[1],
        )
        for h in range(horizon)
    ]


def _metrics(actual: list[float], predicted: list[float | None]) -> tuple[float | None, float | None, float | None]:
    pairs = [(a, p) for a, p in zip(actual, predicted) if p is not None]
    if not pairs:
        return None, None, None
    errors = [a - p for a, p in pairs]
    mae = statistics.fmean(abs(e) for e in errors)
    rmse = math.sqrt(statistics.fmean(e * e for e in errors))
    if any(a == 0 for a, _ in pairs):
        mape = None  # MAPE indefinido quando o real é 0
    else:
        mape = statistics.fmean(abs(e / a) * 100 for e, (a, _) in zip(errors, pairs))
    return mae, rmse, mape


def backtest(values: list[float], method: str, test_size: int = 1) -> BacktestResult | None:
    """Backtesting por corte temporal: treina no início, testa no fim da série.

    Retorna None quando não há treino suficiente para o método.
    """
    n = len(values)
    test_size = max(1, min(test_size, n - 1))
    train = values[: n - test_size]
    test = values[n - test_size :]
    if len(train) < MIN_OBS.get(method, 2) and method != "naive":
        return None
    if method == "naive" and len(train) < 1:
        return None
    predicted = [p.value for p in fit_predict(train, method, len(test))]
    mae, rmse, mape = _metrics(test, predicted)
    return BacktestResult(
        method=method,
        train_size=len(train),
        test_size=len(test),
        mae=mae,
        rmse=rmse,
        mape=mape,
        test_actual=test,
        test_predicted=predicted,
    )


def select_best_method(values: list[float], test_size: int = 1) -> dict:
    """Seleciona o método de menor RMSE no backtest; ingênuo sempre como referência.

    Devolve {"method", "backtests": [...], "naive_rmse", "improvement_vs_naive_pct"}.
    Métodos inelegíveis no treino são listados com backtest null.
    """
    results: list[BacktestResult | None] = []
    for method in ["naive", "moving_average", "linear", "exponential_smoothing"]:
        results.append(backtest(values, method, test_size))
    naive = next((r for r in results if r is not None and r.method == "naive"), None)
    scored = [r for r in results if r is not None and r.rmse is not None]
    best = min(scored, key=lambda r: (r.rmse, METHODS.index(r.method))) if scored else None
    improvement = None
    if naive is not None and best is not None and naive.rmse:
        improvement = (naive.rmse - best.rmse) / naive.rmse * 100
    return {
        "method": best.method if best else "naive",
        "backtests": results,
        "naive_rmse": naive.rmse if naive else None,
        "improvement_vs_naive_pct": improvement,
    }


def forecast_series(
    points: list[Point], horizon: int, method: str | None = None
) -> dict:
    """Projeta a série. Devolve dict com observado, previsto, método, backtest e elegibilidade.

    Se ``method`` for dado, usa-o (e só ele); senão, seleciona o melhor por backtest.
    Séries inelegíveis para o método pedido devolvem ``status: "ineligible"``.
    """
    values = [p.value for p in points]
    periods = [p.period for p in points]
    if method is not None:
        eligibility = assess_eligibility(points, method)
        if not eligibility.eligible:
            return {
                "status": "ineligible",
                "method": method,
                "reason": eligibility.reason,
                "observed": [{"period": p.period, "value": p.value} for p in points],
                "predicted": [],
                "backtest": None,
            }
        chosen = method
        backtest_result = backtest(values, chosen)
    else:
        selection = select_best_method(values)
        chosen = selection["method"]
        backtest_result = next(
            (r for r in selection["backtests"] if r is not None and r.method == chosen), None
        )
        if backtest_result is None:
            return {
                "status": "ineligible",
                "method": chosen,
                "reason": "Série curta demais até para o backtesting (treino insuficiente).",
                "observed": [{"period": p.period, "value": p.value} for p in points],
                "predicted": [],
                "backtest": None,
            }
    raw_predicted = fit_predict(values, chosen, horizon)
    predicted = [
        PredictedPoint(
            period=period,
            value=p.value,
            lower=p.lower,
            upper=p.upper,
        )
        for p, period in zip(raw_predicted, future_periods(periods[-1], horizon))
    ]
    return {
        "status": "completed",
        "method": chosen,
        "reason": None,
        "observed": [{"period": p.period, "value": p.value} for p in points],
        "predicted": [
            {"period": p.period, "value": p.value, "lower": p.lower, "upper": p.upper, "kind": "predicted"}
            for p in predicted
        ],
        "backtest": (
            {
                "method": backtest_result.method,
                "train_size": backtest_result.train_size,
                "test_size": backtest_result.test_size,
                "mae": backtest_result.mae,
                "rmse": backtest_result.rmse,
                "mape": backtest_result.mape,
            }
            if backtest_result is not None
            else None
        ),
    }
