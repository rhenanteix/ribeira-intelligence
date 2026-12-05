"""Testes unitários das regras de insights (Fase 4) — regras puras, sem rede nem banco.

Os pacotes de evidência são SINTÉTICOS (valores inventados só para exercitar
as regras, nunca dados reais).
"""

from ribeira_intelligence.modules.analytics import analyze_series
from ribeira_intelligence.modules.insights.rules import (
    generate_insight_drafts,
)
from ribeira_intelligence.schemas import (
    EconomicOverviewResponse,
    GapAnalysisResponse,
    GapDimension,
    SectorShare,
    SourceInfo,
    TourismOverviewResponse,
    TourismSupplyResponse,
    UnavailableIndicator,
)

SOURCE = SourceInfo(source="ribeira-data-hub")


def _bundle(**overrides):
    """Pacote de evidências mínimo: séries, overview, turismo e lacunas."""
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


def _analysis(indicator, points, unit=None):
    return analyze_series(indicator, points, unit=unit)


def _overview(hhi=None, shares=None):
    return EconomicOverviewResponse(
        ibge_code="3542602",
        gdp=1_210_000_000,
        gdp_per_capita=20000,
        population=60000,
        sector_shares=shares or [],
        hhi=hhi,
        hhi_interpretation="alta concentração setorial" if hhi and hhi > 2500 else None,
        methodology="teste",
        source=SOURCE,
    )


def _supply(total=None, per_1000=None, acc_share=None):
    from ribeira_intelligence.schemas import ProviderCategory

    categories = []
    if acc_share is not None:
        categories.append(
            ProviderCategory(
                indicator="registered_accommodation_providers",
                category="Hospedagem",
                value=10,
                share_percent=acc_share,
                per_1000_residents=0.17,
                reference_period="2024-12",
            )
        )
    return TourismSupplyResponse(
        ibge_code="3542602",
        categories=categories,
        total_providers=total,
        providers_per_1000_residents=per_1000,
        methodology="teste",
        source=SOURCE,
    )


def _tourism_overview():
    return TourismOverviewResponse(ibge_code="3542602", methodology="teste", source=SOURCE)


def _gaps(missing_by_dimension):
    dimensions = []
    for dimension, codes in missing_by_dimension.items():
        dimensions.append(
            GapDimension(
                dimension=dimension,
                available=[],
                missing=[
                    UnavailableIndicator(code=code, name=code, reason="not_in_data_hub_catalog", required_sources=["Fonte X"])
                    for code in codes
                ],
                coverage=0.0,
                priority_sources=["Fonte X"],
            )
        )
    return GapAnalysisResponse(ibge_code="3542602", dimensions=dimensions, methodology="teste", source=SOURCE)


def test_crescimento_forte_vira_mudanca_significativa_alta():
    bundle = _bundle(
        trend_analyses=[_analysis("municipality_gdp", [("2022", 1_000), ("2023", 1_100), ("2024", 1_210)], unit="BRL")],
        series_points={"municipality_gdp": [("2022", 1000), ("2023", 1100), ("2024", 1210)]},
    )
    drafts = generate_insight_drafts(bundle, current_year=2026)
    significant = [d for d in drafts if d.type == "significant_change"]
    assert len(significant) == 1
    assert significant[0].severity == "high"
    assert significant[0].indicator_id == "municipality_gdp"
    assert significant[0].category == "economic"
    assert any("21.0" in str(e["value"]) for e in significant[0].evidence)


def test_crescimento_moderado_vira_growth_medium_e_queda_vira_decline():
    bundle = _bundle(
        trend_analyses=[
            _analysis("municipality_gdp_per_capita", [("2022", 17000), ("2023", 18500), ("2024", 20000)], unit="BRL"),
            _analysis("population_estimate", [("2022", 60000), ("2023", 55000), ("2024", 52000)]),
        ],
        series_points={
            "municipality_gdp_per_capita": [("2022", 17000), ("2023", 18500), ("2024", 20000)],
            "population_estimate": [("2022", 60000), ("2023", 55000), ("2024", 52000)],
        },
    )
    drafts = generate_insight_drafts(bundle, current_year=2026)
    by_type = {d.type: d for d in drafts}
    assert by_type["growth"].severity == "medium"
    assert by_type["decline"].severity == "medium"
    assert by_type["decline"].indicator_id == "population_estimate"
    assert by_type["decline"].category == "territorial"


def test_serie_estavel_vira_stability_e_serie_curta_nao_gera_insight():
    bundle = _bundle(
        trend_analyses=[
            _analysis("population_estimate", [("2022", 100), ("2023", 101), ("2024", 100)]),
            _analysis("municipality_gdp", [("2024", 500)]),
        ],
        series_points={
            "population_estimate": [("2022", 100), ("2023", 101), ("2024", 100)],
            "municipality_gdp": [("2024", 500)],
        },
    )
    drafts = generate_insight_drafts(bundle, current_year=2026)
    assert [d for d in drafts if d.type == "stability"]
    assert not [d for d in drafts if d.indicator_id == "municipality_gdp"]


def test_tendencia_suave_vira_trend_low():
    bundle = _bundle(
        trend_analyses=[_analysis("population_estimate", [("2022", 58000), ("2023", 59000), ("2024", 60000)])],
        series_points={"population_estimate": [("2022", 58000), ("2023", 59000), ("2024", 60000)]},
    )
    drafts = generate_insight_drafts(bundle, current_year=2026)
    trends = [d for d in drafts if d.type == "trend"]
    assert len(trends) == 1
    assert trends[0].severity == "low"


def test_concentracao_hhi_alta_e_moderada():
    shares = [
        SectorShare(sector="Serviços", indicator="services_gva", value=600, share_percent=50.0, reference_period="2024"),
        SectorShare(sector="Indústria", indicator="industry_gva", value=300, share_percent=25.0, reference_period="2024"),
        SectorShare(sector="Agropecuária", indicator="agriculture_gva", value=200, share_percent=16.67, reference_period="2024"),
        SectorShare(sector="Adm. pública", indicator="public_administration_gva", value=100, share_percent=8.33, reference_period="2024"),
    ]
    high = generate_insight_drafts(_bundle(economic_overview=_overview(hhi=3472.0, shares=shares)), current_year=2026)
    assert len(high) == 1
    assert high[0].type == "concentration" and high[0].severity == "high"
    assert "Serviços" in high[0].description

    moderate = generate_insight_drafts(_bundle(economic_overview=_overview(hhi=2000.0, shares=shares)), current_year=2026)
    assert len(moderate) == 1 and moderate[0].severity == "medium"

    low = generate_insight_drafts(_bundle(economic_overview=_overview(hhi=1000.0, shares=shares)), current_year=2026)
    assert low == []


def test_anomalia_identifica_periodo_do_outlier():
    bundle = _bundle(
        trend_analyses=[_analysis("population_estimate", [("2020", 100), ("2021", 101), ("2022", 102), ("2023", 103), ("2024", 500)])],
        series_points={"population_estimate": [("2020", 100), ("2021", 101), ("2022", 102), ("2023", 103), ("2024", 500)]},
    )
    drafts = generate_insight_drafts(bundle, current_year=2026)
    anomalies = [d for d in drafts if d.type == "anomaly"]
    assert len(anomalies) == 1
    assert any(e["reference_period"] == "2024" for e in anomalies[0].evidence)


def test_dado_desatualizado_vira_attention():
    bundle = _bundle(
        trend_analyses=[_analysis("population_estimate", [("2017", 100), ("2018", 100), ("2019", 100)])],
        series_points={"population_estimate": [("2017", 100), ("2018", 100), ("2019", 100)]},
    )
    drafts = generate_insight_drafts(bundle, current_year=2026)
    stale = [d for d in drafts if d.type == "attention"]
    assert len(stale) == 1
    assert "2019" in stale[0].description


def test_lacuna_vira_information_gap_com_severidade_por_codigo():
    bundle = _bundle(
        gaps=_gaps({"economic": ["formal_employment"], "tourism": ["visitor_profile"]})
    )
    drafts = generate_insight_drafts(bundle, current_year=2026)
    by_indicator = {d.indicator_id: d for d in drafts}
    assert by_indicator["formal_employment"].type == "information_gap"
    assert by_indicator["formal_employment"].severity == "medium"
    assert by_indicator["visitor_profile"].severity == "low"
    assert "CAGED" in by_indicator["formal_employment"].description or "Fonte X" in by_indicator["formal_employment"].description


def test_oportunidade_turistica_com_crescimento_do_pib():
    bundle = _bundle(
        trend_analyses=[_analysis("municipality_gdp", [("2022", 1000), ("2023", 1100), ("2024", 1210)], unit="BRL")],
        series_points={"municipality_gdp": [("2022", 1000), ("2023", 1100), ("2024", 1210)]},
        tourism_overview=_tourism_overview(),
        tourism_supply=_supply(total=50, per_1000=0.83),
    )
    drafts = generate_insight_drafts(bundle, current_year=2026)
    opps = [d for d in drafts if d.type == "opportunity"]
    assert len(opps) == 1
    assert opps[0].rule_id == "tourism_growth_low_supply"
    assert opps[0].severity == "medium"


def test_oferta_baixa_sem_crescimento_vira_oportunidade_low_e_hospedagem_baixa_tambem():
    bundle = _bundle(
        tourism_overview=_tourism_overview(),
        tourism_supply=_supply(total=50, per_1000=0.83, acc_share=10.0),
    )
    drafts = generate_insight_drafts(bundle, current_year=2026)
    by_rule = {d.rule_id: d for d in drafts if d.type == "opportunity"}
    assert by_rule["tourism_low_supply_density"].severity == "low"
    assert by_rule["tourism_low_accommodation_share"].severity == "low"


def test_sem_evidencia_nenhum_insight_e_dedup_sem_duplicata():
    assert generate_insight_drafts(_bundle(), current_year=2026) == []
    bundle = _bundle(
        trend_analyses=[_analysis("municipality_gdp", [("2022", 1000), ("2023", 1100), ("2024", 1210)], unit="BRL")],
        series_points={"municipality_gdp": [("2022", 1000), ("2023", 1100), ("2024", 1210)]},
        economic_overview=_overview(hhi=3000.0, shares=[
            SectorShare(sector="Serviços", indicator="services_gva", value=600, share_percent=50.0, reference_period="2024"),
        ]),
        gaps=_gaps({"economic": ["formal_employment", "formal_employment"]}),
    )
    drafts = generate_insight_drafts(bundle, current_year=2026)
    keys = [d.dedup_key for d in drafts]
    assert len(keys) == len(set(keys))
    assert len([d for d in drafts if d.indicator_id == "formal_employment"]) == 1
