"""Testes unitários do Opportunity Engine (Fase 4) — regras puras.

Hipóteses de entrada SINTÉTICAS (iguais às que as Fases 2–3 produziriam).
"""

from ribeira_intelligence.modules.analytics import analyze_series
from ribeira_intelligence.modules.opportunities.rules import build_opportunity_drafts
from ribeira_intelligence.schemas import Opportunity, SourceInfo, TourismSupplyResponse

SOURCE = SourceInfo(source="ribeira-data-hub")


def _opp(id_, category, title, priority="medium", indicators=None):
    return Opportunity(
        id=id_,
        category=category,
        title=title,
        description=f"Descrição sintética de {title}.",
        evidence=["Evidência sintética."],
        indicators=indicators or [],
        priority=priority,
        limitations=["Limitação sintética."],
    )


def _bundle(**overrides):
    bundle = {
        "ibge_code": "3542602",
        "trend_analyses": [],
        "economic_overview": None,
        "tourism_overview": None,
        "tourism_supply": None,
        "gaps": None,
        "series_points": {},
    }
    bundle.update(overrides)
    return bundle


def _supply(total, per_1000):
    return TourismSupplyResponse(
        ibge_code="3542602",
        categories=[],
        total_providers=total,
        providers_per_1000_residents=per_1000,
        methodology="teste",
        source=SOURCE,
    )


def test_enriquece_hipoteses_existentes_com_recomendacoes_e_entidades():
    drafts = build_opportunity_drafts(
        _bundle(),
        economic_opps=[_opp("diversificacao-setorial", "economic", "Hipótese: diversificação")],
        tourism_opps=[_opp("densidade-oferta-baixa", "tourism", "Hipótese: baixa densidade")],
        business_gaps=[_opp("mercado-concentrado", "market_gap", "Hipótese: mercado concentrado")],
    )
    by_rule = {d.rule_id: d for d in drafts}
    assert len(drafts) == 3
    div = by_rule["diversificacao-setorial"]
    assert div.category == "economic_development"
    assert len(div.recommendations) >= 1
    assert "Sebrae" in div.potentially_benefited_entities
    assert "2500" in div.criteria_used
    assert by_rule["densidade-oferta-baixa"].category == "tourism"
    assert by_rule["mercado-concentrado"].category == "entrepreneurship"
    for draft in drafts:
        assert draft.priority in ("low", "medium")
        assert "investimento" not in " ".join(draft.recommendations).lower() or "ordem" not in " ".join(draft.recommendations).lower()


def test_regra_transversal_pib_em_crescimento_com_oferta_baixa():
    bundle = _bundle(
        trend_analyses=[analyze_series("municipality_gdp", [("2022", 1000), ("2023", 1100), ("2024", 1210)], unit="BRL")],
        series_points={"municipality_gdp": [("2022", 1000), ("2023", 1100), ("2024", 1210)]},
        tourism_supply=_supply(total=50, per_1000=0.83),
    )
    drafts = build_opportunity_drafts(bundle, [], [], [])
    assert len(drafts) == 1
    cross = drafts[0]
    assert cross.rule_id == "turismo-vetor-crescimento"
    assert cross.category == "tourism"
    assert cross.priority == "medium"
    assert "municipality_gdp" in cross.related_indicators
    assert len(cross.recommendations) >= 1


def test_regra_transversal_nao_dispara_sem_crescimento_nem_sem_oferta_baixa():
    # PIB estável + oferta baixa: sem a combinação, não há oportunidade transversal.
    bundle = _bundle(
        trend_analyses=[analyze_series("municipality_gdp", [("2022", 1000), ("2023", 1000), ("2024", 1000)], unit="BRL")],
        tourism_supply=_supply(total=50, per_1000=0.83),
    )
    assert build_opportunity_drafts(bundle, [], [], []) == []

    # PIB em crescimento + oferta alta: também não dispara.
    bundle2 = _bundle(
        trend_analyses=[analyze_series("municipality_gdp", [("2022", 1000), ("2023", 1100), ("2024", 1210)], unit="BRL")],
        tourism_supply=_supply(total=500, per_1000=8.33),
    )
    assert build_opportunity_drafts(bundle2, [], [], []) == []


def test_sem_evidencia_nenhuma_oportunidade_e_dedup_por_regra():
    assert build_opportunity_drafts(_bundle(), [], [], []) == []
    drafts = build_opportunity_drafts(
        _bundle(),
        economic_opps=[_opp("diversificacao-setorial", "economic", "A"), _opp("diversificacao-setorial", "economic", "A")],
        tourism_opps=[],
        business_gaps=[],
    )
    assert len(drafts) == 1
