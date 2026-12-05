"""Analytics Engine — motor central de análises estatísticas (Fase 2).

Funções puras, reutilizáveis por todos os módulos. Não acessam rede nem banco:
recebem séries de pontos ``(período, valor)`` e devolvem estatísticas com
metodologia, nº de observações e limitações explícitas.

Regras duras:
- divisão por zero => ``None`` (nunca 0, nunca infinito);
- valores nulos são descartados e CONTADOS (sem imputação silenciosa);
- séries com menos de 2 observações não geram variação/CAGR/correlação;
- valores monetários são tratados como NOMINAIS (sem deflacionar — não há
  índice de preços no catálogo do Hub); isso entra nas limitações;
- correlação NUNCA é apresentada como causalidade (sinalizado no resultado).
"""

from __future__ import annotations

import math
import statistics
from typing import Any

Point = tuple[str | None, float | int | None]
METHODOLOGY = (
    "Estatística descritiva e de séries temporais sobre observações do Ribeira "
    "Data Hub. Valores ausentes são descartados e contados; nenhuma imputação é "
    "feita. Valores monetários são nominais (sem deflação). Correlação não "
    "implica causalidade."
)


def clean_series(points: list[Point]) -> list[tuple[str, float]]:
    """Descarta pontos sem valor e ordena por período (ordem lexicográfica = cronológica para 'YYYY')."""
    cleaned = [(str(p), float(v)) for p, v in points if v is not None]
    cleaned.sort(key=lambda item: item[0])
    return cleaned


def count_missing(points: list[Point]) -> int:
    return sum(1 for _, v in points if v is None)


def describe(values: list[float]) -> dict[str, float | int | None]:
    """Estatística descritiva (desvio-padrão populacional — descreve a série, não estima população)."""
    if not values:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "std": None,
            "variance": None,
            "min": None,
            "max": None,
            "p25": None,
            "p50": None,
            "p75": None,
        }
    quantiles = statistics.quantiles(values, n=4, method="inclusive") if len(values) >= 2 else [values[0]] * 3
    return {
        "count": len(values),
        "mean": statistics.fmean(values),
        "median": statistics.median(values),
        "std": statistics.pstdev(values) if len(values) >= 2 else 0.0,
        "variance": statistics.pvariance(values) if len(values) >= 2 else 0.0,
        "min": min(values),
        "max": max(values),
        "p25": quantiles[0],
        "p50": quantiles[1],
        "p75": quantiles[2],
    }


def absolute_change(first: float | None, last: float | None) -> float | None:
    if first is None or last is None:
        return None
    return last - first


def percent_change(first: float | None, last: float | None) -> float | None:
    """Variação percentual; None quando a base é zero ou ausente."""
    if first is None or last is None or first == 0:
        return None
    return (last - first) / first * 100.0


def cumulative_growth(first: float | None, last: float | None) -> float | None:
    """Crescimento acumulado em fração (ex.: 0,05 = +5%)."""
    pct = percent_change(first, last)
    return pct / 100.0 if pct is not None else None


def cagr(first: float | None, last: float | None, n_periods: int) -> float | None:
    """Taxa composta anual de crescimento; exige valores positivos e n >= 1."""
    if first is None or last is None or n_periods < 1:
        return None
    if first <= 0 or last <= 0:
        return None
    return (last / first) ** (1.0 / n_periods) - 1.0


def moving_average(values: list[float], window: int = 3) -> list[float | None]:
    """Média móvel simples; posições sem janela completa ficam None (sem inventar)."""
    if window < 1:
        raise ValueError("A janela da média móvel deve ser maior que zero.")
    out: list[float | None] = []
    for i in range(len(values)):
        if i + 1 < window:
            out.append(None)
        else:
            out.append(statistics.fmean(values[i + 1 - window : i + 1]))
    return out


def normalize_minmax(values: list[float]) -> list[float] | None:
    """Normalização min-max para [0, 1]; None se todos os valores forem iguais."""
    if not values:
        return []
    lo, hi = min(values), max(values)
    if hi == lo:
        return None
    return [(v - lo) / (hi - lo) for v in values]


def zscores(values: list[float]) -> list[float] | None:
    """Z-score; None se o desvio-padrão for zero."""
    if not values:
        return []
    std = statistics.pstdev(values) if len(values) >= 2 else 0.0
    if std == 0:
        return None
    mean = statistics.fmean(values)
    return [(v - mean) / std for v in values]


def outliers_iqr(values: list[float]) -> list[int]:
    """Índices de outliers pelo critério 1,5 × IQR (Tukey). Precisa de >= 4 valores."""
    if len(values) < 4:
        return []
    q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive")
    iqr = q3 - q1
    lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    return [i for i, v in enumerate(values) if v < lower or v > upper]


def _ranks(values: list[float]) -> list[float]:
    """Ranks com média para empates (para Spearman)."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    return ranks


def pearson(x: list[float], y: list[float]) -> float | None:
    """Correlação de Pearson; None com < 2 pares ou variância zero."""
    if len(x) != len(y) or len(x) < 2:
        return None
    mx, my = statistics.fmean(x), statistics.fmean(y)
    num = sum((a - mx) * (b - my) for a, b in zip(x, y))
    den = math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))
    if den == 0:
        return None
    return num / den


def spearman(x: list[float], y: list[float]) -> float | None:
    """Correlação de Spearman (Pearson sobre os ranks)."""
    if len(x) != len(y) or len(x) < 2:
        return None
    return pearson(_ranks(x), _ranks(y))


def trend_direction(points: list[tuple[str, float]]) -> dict[str, Any]:
    """Tendência por regressão linear (mínimos quadrados) sobre o índice do período.

    Direção: 'crescente' / 'decrescente' / 'estável' (|inclinação| < 1% da média
    por período é tratado como estável). Não afirma causa — só descreve a série.
    """
    if len(points) < 2:
        return {"direction": "insufficient_data", "slope_per_period": None, "r_squared": None}
    xs = list(range(len(points)))
    ys = [v for _, v in points]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    denom = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom if denom else 0.0
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (my + slope * (x - mx))) ** 2 for x, y in zip(xs, ys))
    r2 = 1.0 - ss_res / ss_tot if ss_tot else None
    threshold = abs(my) * 0.01 if my != 0 else 1e-9
    direction = "estável"
    if slope > threshold:
        direction = "crescente"
    elif slope < -threshold:
        direction = "decrescente"
    return {"direction": direction, "slope_per_period": slope, "r_squared": r2}


def analyze_series(
    indicator: str,
    points: list[Point],
    unit: str | None = None,
    *,
    moving_average_window: int = 3,
) -> dict[str, Any]:
    """Análise completa de uma série histórica, com metodologia e limitações."""
    cleaned = clean_series(points)
    missing = count_missing(points)
    values = [v for _, v in cleaned]
    limitations: list[str] = []
    if missing:
        limitations.append(f"{missing} ponto(s) sem valor descartado(s); sem imputação.")
    if len(cleaned) < 2:
        limitations.append("Série com menos de 2 observações: sem variação, CAGR ou tendência.")
    if unit == "BRL":
        limitations.append("Valores monetários nominais: sem deflação (sem índice de preços no catálogo).")
    if len(cleaned) >= 2:
        first_year = cleaned[0][0][:4]
        last_year = cleaned[-1][0][:4]
        if first_year.isdigit() and last_year.isdigit():
            n_years = int(last_year) - int(first_year)
            if n_years != len(cleaned) - 1:
                limitations.append("Série com lacunas entre períodos (anos ausentes).")
    stats = describe(values)
    first = values[0] if values else None
    last = values[-1] if values else None
    n_periods = len(cleaned) - 1
    return {
        "indicator": indicator,
        "unit": unit,
        "methodology": METHODOLOGY,
        "observations": len(cleaned),
        "missing_points": missing,
        "period_start": cleaned[0][0] if cleaned else None,
        "period_end": cleaned[-1][0] if cleaned else None,
        "statistics": stats,
        "absolute_change": absolute_change(first, last),
        "percent_change": percent_change(first, last),
        "cumulative_growth": cumulative_growth(first, last),
        "cagr": cagr(first, last, n_periods) if n_periods >= 1 else None,
        "moving_average": moving_average(values, moving_average_window) if values else [],
        "outlier_indices": outliers_iqr(values),
        "trend": trend_direction(cleaned),
        "limitations": limitations,
    }
