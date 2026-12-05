"""Opportunity Engine — oportunidades territoriais com evidências (Fase 4)."""

from .rules import (
    METHODOLOGY_OPPORTUNITIES,
    RULES_VERSION,
    OpportunityDraft,
    build_opportunity_drafts,
)
from .service import (
    OPPORTUNITY_TTL_DAYS,
    generate_opportunities_for_municipality,
    list_opportunities,
    opportunity_to_response,
    run_generate_opportunities,
    unavailable_opportunity_categories,
)

__all__ = [
    "METHODOLOGY_OPPORTUNITIES",
    "RULES_VERSION",
    "OPPORTUNITY_TTL_DAYS",
    "OpportunityDraft",
    "build_opportunity_drafts",
    "generate_opportunities_for_municipality",
    "list_opportunities",
    "opportunity_to_response",
    "run_generate_opportunities",
    "unavailable_opportunity_categories",
]
