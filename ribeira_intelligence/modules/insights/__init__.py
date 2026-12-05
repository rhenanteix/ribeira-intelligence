"""Insights Engine — regras determinísticas com evidências (Fase 4)."""

from .evidence import collect_evidence
from .rules import (
    METHODOLOGY_INSIGHTS,
    RULES_VERSION,
    InsightDraft,
    generate_insight_drafts,
)
from .service import (
    INSIGHT_TTL_DAYS,
    generate_insights_for_municipality,
    insight_to_response,
    list_insights,
    run_generate_insights,
)

__all__ = [
    "METHODOLOGY_INSIGHTS",
    "RULES_VERSION",
    "INSIGHT_TTL_DAYS",
    "InsightDraft",
    "collect_evidence",
    "generate_insight_drafts",
    "generate_insights_for_municipality",
    "insight_to_response",
    "list_insights",
    "run_generate_insights",
]
