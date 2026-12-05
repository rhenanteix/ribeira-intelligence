"""Opportunity Engine — regras de oportunidade (Fase 4).

As oportunidades NÃO são recalculadas do zero: partem das hipóteses já
produzidas pelas Fases 2–3 (econômico, turístico e lacunas de mercado) e as
enriquecem com recomendações, entidades potencialmente beneficiadas e os
critérios utilizados. Uma regra transversal nova (crescimento do PIB +
baixa oferta turística) usa o pacote de evidências combinado.

Categorias do spec §16: tourism, economic_development, entrepreneurship,
education, qualification, digital_transformation, infrastructure,
sustainability. Sem evidência suficiente, a oportunidade NÃO é gerada — a
categoria aparece como indisponível na resposta (ver service.py).

Prioridade máxima: medium. Recomendações são passos de investigação, nunca
ordens de investimento.
"""

from __future__ import annotations

from dataclasses import dataclass, field

RULES_VERSION = "2026-12-05-v1"

METHODOLOGY_OPPORTUNITIES = (
    "Oportunidades geradas a partir das análises das Fases 2–3 (hipóteses com "
    "evidências) e de uma regra transversal (crescimento do PIB + baixa oferta "
    "turística). Cada oportunidade cita evidências, critérios e limitações; "
    "sem evidência suficiente, a oportunidade não é gerada. Recomendações são "
    "passos de investigação, nunca ordens de investimento."
)

# Mapeamento das categorias internas das Fases 2–3 para as categorias do spec §16.
CATEGORY_MAP = {
    "economic": "economic_development",
    "tourism": "tourism",
    "market_gap": "entrepreneurship",
}

# Enriquecimento por hipótese existente (id -> recomendações, entidades, critério).
ENRICHMENT: dict[str, dict[str, object]] = {
    "diversificacao-setorial": {
        "recommendations": [
            "Mapear os segmentos com menor participação no VAB e avaliar o potencial local de cada um.",
            "Levantar cadeias produtivas presentes no município e gargalos de escala.",
            "Articular Sebrae e consórcio intermunicipal para programas de diversificação.",
        ],
        "entities": ["Prefeitura", "Sebrae", "Consórcio intermunicipal", "Empreendedores locais"],
        "criteria": "HHI do VAB setorial acima de 2500 (alta concentração).",
    },
    "valor-agropecuaria": {
        "recommendations": [
            "Levantar as principais culturas/produções e o destino da produção (in natura vs beneficiada).",
            "Avaliar cadeias de beneficiamento e comercialização com potencial local.",
            "Verificar a demanda por qualificação em agroindústria (depende de dados de emprego, hoje indisponíveis).",
        ],
        "entities": ["Produtores rurais", "Cooperativas", "Sebrae", "Prefeitura"],
        "criteria": "Participação da agropecuária no VAB acima de 40%.",
    },
    "oferta-formal-ausente": {
        "recommendations": [
            "Fazer inventário municipal de prestadores turísticos (formais e informais).",
            "Verificar se a ausência no Cadastur é sub-registro ou ausência real de oferta.",
            "Articular cadastramento no Cadastur com os prestadores identificados.",
        ],
        "entities": ["Prefeitura", "Prestadores de turismo locais", "MTur (Cadastur)"],
        "criteria": "Total de prestadores turísticos registrados (Cadastur) igual a 0.",
    },
    "densidade-oferta-baixa": {
        "recommendations": [
            "Fazer inventário municipal para confirmar a densidade real da oferta.",
            "Pesquisar a demanda turística (visitas, origem, permanência) antes de concluir que há lacuna.",
            "Avaliar programas de formalização e capacitação de prestadores.",
        ],
        "entities": ["Prefeitura", "Prestadores de turismo locais", "Sebrae"],
        "criteria": "Menos de 1 prestador registrado por 1.000 habitantes (limiar heurístico).",
    },
    "hospedagem-proporcao-baixa": {
        "recommendations": [
            "Levantar a capacidade real de hospedagem (leitos/quartos) — dado hoje indisponível.",
            "Pesquisar a demanda de pernoite antes de concluir que há gargalo.",
            "Avaliar incentivos a pequenos meios de hospedagem, se a demanda for confirmada.",
        ],
        "entities": ["Empreendedores de hospedagem", "Prefeitura", "Sebrae"],
        "criteria": "Hospedagem abaixo de 20% dos prestadores turísticos registrados.",
    },
    "mercado-concentrado": {
        "recommendations": [
            "Mapear segmentos com baixa participação no VAB e potencial de mercado local.",
            "Levantar dados de empresas por CNAE (fonte hoje indisponível) para identificar mercados pouco atendidos.",
        ],
        "entities": ["Prefeitura", "Sebrae", "Empreendedores locais"],
        "criteria": "HHI do VAB setorial acima de 2500 (alta concentração).",
    },
    "hospedagem-ausente": {
        "recommendations": [
            "Confirmar com inventário municipal se há hospedagem informal não registrada.",
            "Avaliar a demanda de pernoite antes de concluir que há mercado.",
        ],
        "entities": ["Empreendedores de hospedagem", "Prefeitura"],
        "criteria": "Prestadores de hospedagem registrados (Cadastur) iguais a 0, com outros prestadores presentes.",
    },
}


@dataclass
class OpportunityDraft:
    """Oportunidade ainda não persistida (o serviço resolve dedup/versionamento)."""

    rule_id: str
    category: str
    title: str
    description: str
    evidence: list[dict] = field(default_factory=list)
    related_indicators: list[str] = field(default_factory=list)
    potentially_benefited_entities: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    priority: str = "low"  # low | medium
    criteria_used: str = ""

    @property
    def dedup_key(self) -> str:
        """Chave natural de deduplicação: a regra (uma por município)."""
        return self.rule_id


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


def _enrich(opportunity, rule_id: str) -> OpportunityDraft:
    """Converte uma hipótese das Fases 2–3 em oportunidade enriquecida."""
    enrichment = ENRICHMENT.get(rule_id, {})
    evidence = [
        _ev(None, text) for text in opportunity.evidence
    ]
    return OpportunityDraft(
        rule_id=rule_id,
        category=CATEGORY_MAP.get(opportunity.category, "economic_development"),
        title=opportunity.title,
        description=opportunity.description,
        evidence=evidence,
        related_indicators=list(opportunity.indicators),
        potentially_benefited_entities=[str(e) for e in enrichment.get("entities", [])],
        recommendations=[str(r) for r in enrichment.get("recommendations", [])],
        limitations=list(opportunity.limitations),
        priority=opportunity.priority,
        criteria_used=str(enrichment.get("criteria", "Hipótese das Fases 2–3, com evidências citadas.")),
    )


def build_opportunity_drafts(bundle: dict, economic_opps, tourism_opps, business_gaps) -> list[OpportunityDraft]:
    """Monta as oportunidades a partir das hipóteses existentes + regra transversal."""
    drafts: list[OpportunityDraft] = []
    for opp in economic_opps:
        drafts.append(_enrich(opp, opp.id))
    for opp in tourism_opps:
        drafts.append(_enrich(opp, opp.id))
    for gap in business_gaps:
        drafts.append(_enrich(gap, gap.id))

    # Regra transversal: PIB em crescimento + baixa oferta turística formal.
    gdp_pct = None
    for analysis in bundle.get("trend_analyses", []):
        if analysis["indicator"] == "municipality_gdp":
            gdp_pct = analysis["percent_change"]
    supply = bundle.get("tourism_supply")
    if (
        gdp_pct is not None
        and gdp_pct >= 10.0
        and supply is not None
        and supply.providers_per_1000_residents is not None
        and supply.providers_per_1000_residents < 1.0
    ):
        drafts.append(
            OpportunityDraft(
                rule_id="turismo-vetor-crescimento",
                category="tourism",
                title="Turismo como vetor do crescimento econômico",
                description=(
                    f"O PIB cresceu {gdp_pct:+.1f}% no período analisado, mas a oferta turística "
                    f"formal é de apenas {supply.providers_per_1000_residents:.2f} prestador(es) "
                    "por 1.000 habitantes. Se houver demanda turística, o turismo pode ser um "
                    "vetor de crescimento — a confirmar com pesquisa de demanda."
                ),
                evidence=[
                    _ev("municipality_gdp", "Variação do PIB no período", round(gdp_pct, 2)),
                    _ev("registered_tourism_providers", "Prestadores por 1.000 habitantes", supply.providers_per_1000_residents),
                ],
                related_indicators=["municipality_gdp", "registered_tourism_providers", "population_estimate"],
                potentially_benefited_entities=["Prefeitura", "Prestadores de turismo locais", "Sebrae", "Empreendedores de hospedagem e alimentação"],
                recommendations=[
                    "Pesquisar a demanda turística real (visitas, origem, permanência, gastos) antes de qualquer decisão.",
                    "Fazer inventário municipal de atrativos e prestadores para medir a oferta real.",
                    "Avaliar a capacidade de hospedagem e alimentação frente à demanda medida.",
                ],
                limitations=["Sem dados de demanda, o potencial turístico é hipótese, não medida."],
                priority="medium",
                criteria_used="Variação do PIB >= 10% no período + menos de 1 prestador turístico registrado por 1.000 habitantes.",
            )
        )

    # Deduplicação defensiva por regra.
    seen: set[str] = set()
    unique: list[OpportunityDraft] = []
    for draft in drafts:
        if draft.dedup_key in seen:
            continue
        seen.add(draft.dedup_key)
        unique.append(draft)
    return unique
