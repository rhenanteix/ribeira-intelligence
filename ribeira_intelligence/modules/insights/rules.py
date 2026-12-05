"""Insights Engine — regras DETERMINÍSTICAS (Fase 4).

Funções puras sobre um "pacote de evidências" já coletado (ver
``evidence.py``): séries analisadas, overview econômico, oferta turística e
lacunas. Nada de LLM, nada de insight sem evidência: cada regra só dispara
quando os dados que a sustentam existem, e cada insight carrega as evidências
que o geraram.

Limiares configuráveis aqui (versionados em ``RULES_VERSION`` — mudar um
limiar exige nova versão, para que insights antigos permaneçam rastreáveis):

- crescimento/queda: variação percentual >= 10% no período da série
  (>= 20% = "mudança significativa", severidade alta);
- tendência: direção crescente/decrescente com |variação| entre 2% e 10%;
- estabilidade: |variação| < 2% e direção "estável", com >= 3 observações;
- concentração: HHI > 2500 (alta) ou 1500–2500 (moderada);
- anomalia: ponto fora de 1,5 × IQR (critério do Analytics Engine);
- dado desatualizado: período de referência >= 5 anos atrás;
- lacuna de informação: indicador previsto sem fonte no catálogo do Hub.

Tipos (spec §15): growth, decline, trend, opportunity, attention,
concentration, significant_change, information_gap, stability, anomaly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

RULES_VERSION = "2026-12-05-v1"

# --- limiares (configuráveis; versionados com as regras) ----------------------
GROWTH_THRESHOLD_PCT = 10.0
SIGNIFICANT_CHANGE_PCT = 20.0
TREND_MIN_PCT = 2.0
STABILITY_MAX_PCT = 2.0
STABILITY_MIN_OBSERVATIONS = 3
HHI_HIGH = 2500.0
HHI_MODERATE = 1500.0
STALE_YEARS = 5
LOW_TOURISM_DENSITY_PER_1000 = 1.0
LOW_ACCOMMODATION_SHARE_PCT = 20.0

METHODOLOGY_INSIGHTS = (
    "Insights gerados por regras determinísticas versionadas "
    f"({RULES_VERSION}) sobre observações do Ribeira Data Hub: séries "
    "históricas analisadas pelo Analytics Engine, concentração setorial (HHI), "
    "oferta turística Cadastur e lacunas de informação. Cada insight cita as "
    "evidências que o sustentam; sem evidência, não há insight. Correlação "
    "não implica causalidade."
)

# Categoria do insight por indicador (demográficos -> territorial).
INDICATOR_CATEGORIES: dict[str, str] = {
    "population_estimate": "territorial",
    "census_population": "territorial",
    "census_territorial_area": "territorial",
    "population_density": "territorial",
    "municipality_gdp": "economic",
    "municipality_gdp_per_capita": "economic",
    "agriculture_gva": "economic",
    "industry_gva": "economic",
    "services_gva": "economic",
    "public_administration_gva": "economic",
    "registered_accommodation_providers": "tourism",
    "registered_food_service_providers": "tourism",
    "registered_travel_agencies": "tourism",
    "registered_tourism_providers": "tourism",
}

# Lacunas cuja ausência pesa mais na tomada de decisão (severidade medium);
# as demais lacunas são low. Nenhuma lacuna é high: ausência de dado é
# atenção, não emergência.
GAP_SEVERITY_MEDIUM = {
    "formal_employment",
    "employment_balance",
    "number_of_businesses",
    "cnae_distribution",
    "digital_maturity_index",
    # Fase 5: lacunas educacionais e ambientais que pesam na decisão.
    "school_enrollment",
    "ideb",
    "water_resources",
    "sanitation_coverage",
}

# Nome legível do indicador, para títulos/descrições (fallback: o código).
INDICATOR_NAMES: dict[str, str] = {
    "population_estimate": "população estimada",
    "census_population": "população censitária",
    "municipality_gdp": "PIB municipal",
    "municipality_gdp_per_capita": "PIB per capita",
    "registered_tourism_providers": "prestadores turísticos cadastrados",
}


@dataclass
class InsightDraft:
    """Insight ainda não persistido (o serviço resolve dedup/versionamento)."""

    rule_id: str
    category: str
    type: str
    title: str
    description: str
    severity: str  # low | medium | high
    indicator_id: str | None = None
    reference_period: str | None = None
    evidence: list[dict] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)

    @property
    def dedup_key(self) -> tuple[str, str, str]:
        """Chave natural de deduplicação: (regra, indicador, período)."""
        return (self.rule_id, self.indicator_id or "", self.reference_period or "")


def _ev(
    indicator: str | None,
    description: str,
    value: float | int | str | None = None,
    reference_period: str | None = None,
) -> dict:
    return {
        "indicator": indicator,
        "description": description,
        "value": value,
        "reference_period": reference_period,
        "source": "ribeira-data-hub",
    }


def _year(period: str | None) -> int | None:
    if not period:
        return None
    try:
        return int(str(period)[:4])
    except ValueError:
        return None


def _pct_text(pct: float) -> str:
    return f"{pct:+.1f}%"


def _series_insights(bundle: dict, current_year: int) -> list[InsightDraft]:
    """Regras sobre séries históricas (crescimento, queda, tendência, etc.)."""
    drafts: list[InsightDraft] = []
    for analysis in bundle.get("trend_analyses", []):
        code = analysis["indicator"]
        observations = analysis["observations"]
        if observations < 2:
            # Série insuficiente: nenhuma afirmação sobre evolução é feita.
            continue
        pct = analysis["percent_change"]
        direction = analysis["trend"]["direction"]
        category = INDICATOR_CATEGORIES.get(code, "territorial")
        name = INDICATOR_NAMES.get(code, code)
        period = f"{analysis['period_start']}–{analysis['period_end']}"
        evidence = [
            _ev(code, f"Variação percentual no período {period}", round(pct, 2) if pct is not None else None, analysis["period_end"]),
            _ev(code, "CAGR no período", round(analysis["cagr"] * 100, 2) if analysis["cagr"] is not None else None, analysis["period_end"]),
            _ev(code, f"Observações na série: {observations}", observations, analysis["period_end"]),
        ]
        # Primeiro e último valores observados (os pontos estão no pacote).
        points = bundle.get("series_points", {}).get(code, [])
        if points:
            first_p, first_v = points[0]
            last_p, last_v = points[-1]
            evidence.insert(0, _ev(code, f"Primeira observação da série ({first_p})", first_v, first_p))
            evidence.append(_ev(code, f"Última observação da série ({last_p})", last_v, last_p))
        limitations = list(analysis["limitations"])
        if pct is not None and abs(pct) >= SIGNIFICANT_CHANGE_PCT:
            verb = "cresceu" if pct > 0 else "caiu"
            drafts.append(
                InsightDraft(
                    rule_id="series_significant_change",
                    category=category,
                    type="significant_change",
                    title=f"Mudança significativa: {name} {verb} {_pct_text(pct)}",
                    description=(
                        f"A {name} {verb} {_pct_text(pct)} entre {analysis['period_start']} e "
                        f"{analysis['period_end']} ({observations} observações). Variação acima "
                        f"do limiar de {SIGNIFICANT_CHANGE_PCT:.0f}% — investigar o que mudou no "
                        "período antes de qualquer conclusão."
                    ),
                    severity="high",
                    indicator_id=code,
                    reference_period=analysis["period_end"],
                    evidence=evidence,
                    limitations=limitations,
                )
            )
        elif pct is not None and abs(pct) >= GROWTH_THRESHOLD_PCT:
            verb = "cresceu" if pct > 0 else "caiu"
            drafts.append(
                InsightDraft(
                    rule_id="series_growth_decline",
                    category=category,
                    type="growth" if pct > 0 else "decline",
                    title=f"{'Crescimento' if pct > 0 else 'Queda'}: {name} {verb} {_pct_text(pct)}",
                    description=(
                        f"A {name} {verb} {_pct_text(pct)} entre {analysis['period_start']} e "
                        f"{analysis['period_end']} ({observations} observações)."
                    ),
                    severity="medium",
                    indicator_id=code,
                    reference_period=analysis["period_end"],
                    evidence=evidence,
                    limitations=limitations,
                )
            )
        elif direction in ("crescente", "decrescente") and pct is not None and abs(pct) >= TREND_MIN_PCT:
            r2 = analysis["trend"]["r_squared"]
            r2_text = f"R²={r2:.2f}" if r2 is not None else "R² não calculável"
            drafts.append(
                InsightDraft(
                    rule_id="series_trend",
                    category=category,
                    type="trend",
                    title=f"Tendência {direction}: {name}",
                    description=(
                        f"A {name} apresenta tendência {direction} (regressão linear sobre a "
                        f"série, {r2_text}), com "
                        f"variação de {_pct_text(pct)} no período. Tendência descreve a série; "
                        "não afirma causa."
                    ),
                    severity="low",
                    indicator_id=code,
                    reference_period=analysis["period_end"],
                    evidence=evidence,
                    limitations=limitations + ["Tendência por regressão linear: descreve, não explica."],
                )
            )
        elif (
            pct is not None
            and abs(pct) < STABILITY_MAX_PCT
            and direction == "estável"
            and observations >= STABILITY_MIN_OBSERVATIONS
        ):
            drafts.append(
                InsightDraft(
                    rule_id="series_stability",
                    category=category,
                    type="stability",
                    title=f"Estabilidade: {name} praticamente estável",
                    description=(
                        f"A {name} variou apenas {_pct_text(pct)} entre {analysis['period_start']} e "
                        f"{analysis['period_end']} ({observations} observações), abaixo do limiar "
                        f"de {STABILITY_MAX_PCT:.0f}% — comportamento estável no período."
                    ),
                    severity="low",
                    indicator_id=code,
                    reference_period=analysis["period_end"],
                    evidence=evidence,
                    limitations=limitations,
                )
            )
        # Anomalia: pontos fora de 1,5 × IQR, com os períodos identificados.
        outlier_indices = analysis["outlier_indices"]
        if outlier_indices and points:
            outlier_evidence = [
                _ev(code, f"Ponto atípico em {points[i][0]} (1,5 × IQR)", points[i][1], points[i][0])
                for i in outlier_indices
                if 0 <= i < len(points)
            ]
            if outlier_evidence:
                drafts.append(
                    InsightDraft(
                        rule_id="series_anomaly",
                        category=category,
                        type="anomaly",
                        title=f"Anomalia na série: {name}",
                        description=(
                            f"{len(outlier_evidence)} ponto(s) da série de {name} está(ão) fora do "
                            "intervalo 1,5 × IQR (critério de Tukey). Pode ser erro de dado, "
                            "revisão metodológica ou evento real — verificar a fonte antes de usar."
                        ),
                        severity="medium",
                        indicator_id=code,
                        reference_period=analysis["period_end"],
                        evidence=outlier_evidence,
                        limitations=limitations + ["Outlier estatístico não é, por si só, erro: exige verificação."],
                    )
                )
        # Dado desatualizado: último período >= 5 anos atrás.
        end_year = _year(analysis["period_end"])
        if end_year is not None and current_year - end_year >= STALE_YEARS:
            drafts.append(
                InsightDraft(
                    rule_id="series_stale_data",
                    category=category,
                    type="attention",
                    title=f"Atenção: {name} desatualizada ({analysis['period_end']})",
                    description=(
                        f"A série de {name} termina em {analysis['period_end']}, "
                        f"{current_year - end_year} anos atrás (limiar: {STALE_YEARS} anos). "
                        "Análises sobre este indicador usam dado defasado."
                    ),
                    severity="medium",
                    indicator_id=code,
                    reference_period=analysis["period_end"],
                    evidence=[_ev(code, "Último período disponível", None, analysis["period_end"])],
                    limitations=["Indicador desatualizado: aguardar nova publicação do Hub/IBGE."],
                )
            )
    return drafts


def _concentration_insight(bundle: dict) -> list[InsightDraft]:
    overview = bundle.get("economic_overview")
    if overview is None or overview.hhi is None:
        return []
    hhi = overview.hhi
    if hhi <= HHI_MODERATE:
        return []
    severity = "high" if hhi > HHI_HIGH else "medium"
    top = max(overview.sector_shares, key=lambda s: s.share_percent or 0.0) if overview.sector_shares else None
    description = (
        f"Alta concentração setorial (HHI {hhi:.0f})" if hhi > HHI_HIGH else f"Concentração setorial moderada (HHI {hhi:.0f})"
    )
    if top is not None:
        description += f": {top.sector} responde por {top.share_percent:.1f}% do VAB."
    description += " A dependência de poucos setores amplia a exposição a choques setoriais."
    return [
        InsightDraft(
            rule_id="sector_concentration",
            category="economic",
            type="concentration",
            title=f"Concentração setorial (HHI {hhi:.0f})",
            description=description,
            severity=severity,
            indicator_id=None,
            reference_period=overview.indicators[0].reference_period if overview.indicators else None,
            evidence=[
                _ev("municipality_gdp", "HHI do VAB setorial (0–10000)", hhi),
                *[
                    _ev(s.indicator, f"Participação do setor {s.sector} no VAB", s.share_percent, s.reference_period)
                    for s in overview.sector_shares
                ],
            ],
            limitations=list(overview.limitations),
        )
    ]


def _tourism_insights(bundle: dict) -> list[InsightDraft]:
    drafts: list[InsightDraft] = []
    supply = bundle.get("tourism_supply")
    overview = bundle.get("tourism_overview")
    if supply is None or overview is None:
        return drafts
    total = supply.total_providers
    per_1000 = supply.providers_per_1000_residents
    gdp_pct = None
    for analysis in bundle.get("trend_analyses", []):
        if analysis["indicator"] == "municipality_gdp":
            gdp_pct = analysis["percent_change"]
    if total is not None and per_1000 is not None and per_1000 < LOW_TOURISM_DENSITY_PER_1000:
        evidence = [
            _ev("registered_tourism_providers", "Prestadores turísticos registrados (Cadastur)", total),
            _ev("registered_tourism_providers", "Prestadores por 1.000 habitantes", per_1000),
        ]
        if gdp_pct is not None and gdp_pct >= GROWTH_THRESHOLD_PCT:
            drafts.append(
                InsightDraft(
                    rule_id="tourism_growth_low_supply",
                    category="tourism",
                    type="opportunity",
                    title="PIB em crescimento com baixa oferta turística formal",
                    description=(
                        f"O PIB cresceu {_pct_text(gdp_pct)} no período analisado, mas há apenas "
                        f"{per_1000:.2f} prestador(es) turístico(s) registrado(s) por 1.000 "
                        "habitantes. A oferta formal pode não acompanhar o crescimento — "
                        "confirmar com inventário municipal e dados de demanda (hoje indisponíveis)."
                    ),
                    severity="medium",
                    indicator_id="registered_tourism_providers",
                    reference_period=None,
                    evidence=evidence + [_ev("municipality_gdp", "Variação do PIB no período", round(gdp_pct, 2))],
                    limitations=["Sem dados de demanda, não se sabe se há lacuna real de oferta."],
                )
            )
        else:
            drafts.append(
                InsightDraft(
                    rule_id="tourism_low_supply_density",
                    category="tourism",
                    type="opportunity",
                    title="Baixa densidade de oferta turística formal",
                    description=(
                        f"Apenas {per_1000:.2f} prestador(es) turístico(s) registrado(s) por 1.000 "
                        "habitantes (limiar heurístico: 1,00). A oferta formal registrada é baixa "
                        "— confirmar com inventário municipal se é sub-registro ou ausência real."
                    ),
                    severity="low",
                    indicator_id="registered_tourism_providers",
                    reference_period=None,
                    evidence=evidence,
                    limitations=["Limiar de 1,00 é heurístico, não científico; zero no Cadastur pode ser sub-registro."],
                )
            )
    acc = next((c for c in supply.categories if c.indicator == "registered_accommodation_providers"), None)
    if acc is not None and acc.share_percent is not None and acc.share_percent < LOW_ACCOMMODATION_SHARE_PCT and total:
        drafts.append(
            InsightDraft(
                rule_id="tourism_low_accommodation_share",
                category="tourism",
                type="opportunity",
                title="Hospedagem com baixa participação na oferta registrada",
                description=(
                    f"A hospedagem responde por {acc.share_percent:.1f}% dos prestadores "
                    "registrados. Se houver demanda de pernoite, a hospedagem pode ser o "
                    "gargalo — confirmar com dados de visitação, hoje indisponíveis."
                ),
                severity="low",
                indicator_id="registered_accommodation_providers",
                reference_period=acc.reference_period,
                evidence=[
                    _ev("registered_accommodation_providers", "Participação da hospedagem na oferta registrada", acc.share_percent, acc.reference_period),
                    _ev("registered_tourism_providers", "Total de prestadores registrados", total),
                ],
                limitations=["Participação no Cadastur não mede capacidade (leitos) nem demanda de pernoite."],
            )
        )
    return drafts


def _gap_insights(bundle: dict) -> list[InsightDraft]:
    """Uma lacuna por indicador ausente — o insight É a ausência documentada."""
    drafts: list[InsightDraft] = []
    gaps = bundle.get("gaps")
    if gaps is None:
        return drafts
    for dimension in gaps.dimensions:
        for missing in dimension.missing:
            drafts.append(
                InsightDraft(
                    rule_id="information_gap",
                    category=dimension.dimension,
                    type="information_gap",
                    title=f"Lacuna de informação: {missing.name or missing.code}",
                    description=(
                        f"O indicador {missing.name or missing.code} não tem fonte no catálogo "
                        f"do Data Hub (motivo: {missing.reason or 'indisponível'}). Sem ele, "
                        f"análises da dimensão {dimension.dimension} ficam incompletas. Fontes "
                        f"necessárias: {', '.join(missing.required_sources) if missing.required_sources else 'não informadas'}."
                    ),
                    severity="medium" if missing.code in GAP_SEVERITY_MEDIUM else "low",
                    indicator_id=missing.code,
                    reference_period=None,
                    evidence=[
                        _ev(missing.code, "Fontes necessárias para produzir a análise", None),
                    ],
                    limitations=["Insight de lacuna: descreve ausência de dado, não mede o fenômeno."],
                )
            )
    return drafts


def generate_insight_drafts(bundle: dict, current_year: int | None = None) -> list[InsightDraft]:
    """Aplica todas as regras ao pacote de evidências. Puro e determinístico."""
    year = current_year or datetime.now().year
    drafts: list[InsightDraft] = []
    drafts.extend(_series_insights(bundle, year))
    drafts.extend(_concentration_insight(bundle))
    drafts.extend(_tourism_insights(bundle))
    drafts.extend(_gap_insights(bundle))
    # Deduplicação defensiva: uma regra não dispara duas vezes para a mesma chave.
    seen: set[tuple[str, str, str]] = set()
    unique: list[InsightDraft] = []
    for draft in drafts:
        if draft.dedup_key in seen:
            continue
        seen.add(draft.dedup_key)
        unique.append(draft)
    return unique
