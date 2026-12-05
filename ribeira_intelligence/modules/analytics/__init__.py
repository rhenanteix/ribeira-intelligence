"""Analytics Engine — motor central de análises estatísticas reutilizável."""

from .engine import (
    METHODOLOGY,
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

__all__ = [
    "METHODOLOGY",
    "absolute_change",
    "analyze_series",
    "cagr",
    "clean_series",
    "cumulative_growth",
    "describe",
    "moving_average",
    "normalize_minmax",
    "outliers_iqr",
    "pearson",
    "percent_change",
    "spearman",
    "trend_direction",
    "zscores",
]
