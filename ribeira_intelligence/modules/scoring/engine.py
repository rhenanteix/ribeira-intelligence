"""Scoring Engine — matemática pura dos índices compostos (Fase 6).

Funções puras, sem rede nem banco: recebem valores do município-alvo e da
região de referência e devolvem score 0–100, cobertura e contribuições.

Regras (ver ``catalog.py`` e ``docs/SCORING_METHODOLOGY.md``):
- normalização min-max sobre os valores da região de referência; se todos os
  valores da região forem iguais, o componente não discrimina (None);
- direção: ``higher_is_better`` usa o min-max direto; ``lower_is_better``
  usa 1 − min-max;
- cobertura PONDERADA: soma dos pesos dos componentes disponíveis / peso
  total; abaixo de ``MIN_COVERAGE`` o índice não é calculado;
- score = 100 × Σ(peso × normalizado) / Σ(pesos disponíveis);
- contribuição de um componente, em pontos do score: 100 × peso ×
  normalizado / Σ(pesos disponíveis).
"""

from __future__ import annotations

from .catalog import MIN_COVERAGE, MIN_REFERENCE_VALUES, SCORE_MAX


def normalize_value(value: float, region_values: list[float], direction: str) -> float | None:
    """Min-max de um valor sobre a região; None sem variação ou sem valores."""
    if not region_values or len(region_values) < MIN_REFERENCE_VALUES:
        return None
    lo, hi = min(region_values), max(region_values)
    if hi == lo:
        return None
    normalized = (value - lo) / (hi - lo)
    if direction == "lower_is_better":
        normalized = 1.0 - normalized
    elif direction != "higher_is_better":
        raise ValueError(f"Direção desconhecida: {direction!r}")
    return normalized


def weighted_coverage(available_weights: list[float], total_weight: float) -> float | None:
    """Fração ponderada de componentes com dados; None sem peso total."""
    if total_weight <= 0:
        return None
    return sum(available_weights) / total_weight


def compute_score(
    components: list[dict],
) -> dict:
    """Calcula um índice a partir de componentes já resolvidos.

    Cada componente: ``{"weight": float, "normalized": float | None}``.
    Retorna ``{"score": float | None, "coverage": float, "status": ...,
    "reason": str | None, "contributions": {indicator: pontos}}``.
    """
    total_weight = sum(c["weight"] for c in components)
    available = [c for c in components if c.get("normalized") is not None]
    coverage = weighted_coverage([c["weight"] for c in available], total_weight)
    if coverage is None:
        return {
            "score": None,
            "coverage": None,
            "status": "unavailable",
            "reason": "no_components_defined",
            "contributions": {},
        }
    if coverage < MIN_COVERAGE:
        return {
            "score": None,
            "coverage": round(coverage, 4),
            "status": "unavailable",
            "reason": "insufficient_coverage",
            "contributions": {},
        }
    available_weight = sum(c["weight"] for c in available)
    score = SCORE_MAX * sum(c["weight"] * c["normalized"] for c in available) / available_weight
    contributions = {
        c["indicator"]: round(
            SCORE_MAX * c["weight"] * c["normalized"] / available_weight, 2
        )
        for c in available
    }
    return {
        "score": round(score, 2),
        "coverage": round(coverage, 4),
        "status": "available",
        "reason": None,
        "contributions": contributions,
    }
