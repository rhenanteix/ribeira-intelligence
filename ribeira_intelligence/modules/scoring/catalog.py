"""Catálogo de índices compostos — Ribeira Intelligence (Fase 6).

Cada índice é DEFINIDO AQUI, em um só lugar, com versão de metodologia:
indicadores, pesos, direção desejável e cobertura mínima. Os pesos são
EXPERIMENTAIS e configuráveis — nunca verdades científicas: mudá-los exige
nova versão de metodologia (``METHODOLOGY_VERSION``) para preservar a
comparabilidade temporal. Ver ``docs/SCORING_METHODOLOGY.md``.

Regras aplicadas a todos os índices:
- só entram indicadores que existem de verdade no catálogo do Hub
  (``domain/indicators.py``) ou derivados deles (diversificação do VAB e
  prestadores por 1.000 habitantes, calculados a partir de indicadores reais);
- cobertura mínima: fração PONDERADA de componentes com dados; abaixo dela
  o índice NÃO é calculado (retorna ``unavailable`` com cobertura e o que
  falta) — nunca um número parcial disfarçado de índice;
- normalização min-max sobre a região de referência (Vale do Ribeira, 22
  municípios explícitos em ``modules/territorial/regions.py``): um índice é
  sempre RELATIVO à região, nunca absoluto;
- cada componente precisa de pelo menos ``MIN_REFERENCE_VALUES`` municípios
  da região com valor para ser normalizado; sem variação na região (todos os
  valores iguais), o componente não discrimina e fica indisponível.

Consequência honesta (Fase 6): educação, sustentabilidade e empresas têm
ZERO indicadores reais no catálogo — esses três índices sempre retornam
``unavailable`` até as fontes serem publicadas no Hub. O índice de turismo
depende do Cadastur, cujo conector do Hub tem ``collect()`` vazio (stub):
na prática, também deve ficar indisponível até a ingestão existir.
"""

from __future__ import annotations

METHODOLOGY_VERSION = "2026-12-05-v1"

# Região de referência da normalização min-max (lista explícita de IBGEs).
REFERENCE_REGION_ID = "vale-do-ribeira"

# Cobertura mínima PONDERADA para calcular um índice (0,60 = 60% do peso
# total precisa ter dados). Justificativa: abaixo de 60% o número deixaria
# de representar o índice definido e passaria a representar só o subconjunto
# disponível — é preferível declarar indisponível.
MIN_COVERAGE = 0.60

# Nº mínimo de municípios da região com valor para normalizar um componente.
# Com menos de 3 valores, o min-max degenera (0 e 100 triviais).
MIN_REFERENCE_VALUES = 3

# Escala do índice (0–100), quando calculado.
SCORE_MIN = 0.0
SCORE_MAX = 100.0


class IndexComponent:
    """Um componente de um índice composto."""

    def __init__(
        self,
        indicator: str,
        label: str,
        weight: float,
        direction: str = "higher_is_better",
        kind: str = "indicator",
        unit: str | None = None,
        required_sources: list[str] | None = None,
    ):
        self.indicator = indicator
        self.label = label
        self.weight = weight
        self.direction = direction  # higher_is_better | lower_is_better
        self.kind = kind  # indicator | derived (diversificação, por 1.000 hab.)
        self.unit = unit
        self.required_sources = required_sources or []

    def to_dict(self) -> dict:
        return {
            "indicator": self.indicator,
            "label": self.label,
            "weight": self.weight,
            "direction": self.direction,
            "kind": self.kind,
            "unit": self.unit,
            "required_sources": self.required_sources,
        }


class IndexDefinition:
    """Definição completa de um índice composto."""

    def __init__(
        self,
        index_id: str,
        name: str,
        description: str,
        components: list[IndexComponent],
    ):
        self.index_id = index_id
        self.name = name
        self.description = description
        self.components = components
        total = sum(c.weight for c in components)
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"Pesos de {index_id} somam {total}, esperado 1,0.")

    @property
    def total_weight(self) -> float:
        return sum(c.weight for c in self.components)

    def to_dict(self) -> dict:
        return {
            "index_id": self.index_id,
            "name": self.name,
            "description": self.description,
            "methodology_version": METHODOLOGY_VERSION,
            "reference_region": REFERENCE_REGION_ID,
            "min_coverage": MIN_COVERAGE,
            "min_reference_values": MIN_REFERENCE_VALUES,
            "scale": [SCORE_MIN, SCORE_MAX],
            "components": [c.to_dict() for c in self.components],
        }


# --- índices ---------------------------------------------------------------
# Pesos EXPERIMENTAIS (documentados como tais em docs/SCORING_METHODOLOGY.md).

INDEX_CATALOG: dict[str, IndexDefinition] = {
    "ribeira-economic-index": IndexDefinition(
        index_id="ribeira-economic-index",
        name="Ribeira Economic Index",
        description=(
            "Desenvolvimento econômico municipal: PIB per capita, escala do PIB "
            "e diversificação setorial (VAB). Só usa indicadores reais do Hub."
        ),
        components=[
            IndexComponent("municipality_gdp_per_capita", "PIB per capita", 0.50, unit="BRL"),
            IndexComponent("municipality_gdp", "PIB municipal", 0.20, unit="BRL"),
            IndexComponent(
                "gva_diversification",
                "Diversificação setorial (1 − HHI/10000, sobre o VAB)",
                0.30,
                kind="derived",
                unit="index 0-1",
            ),
        ],
    ),
    "ribeira-territorial-development-index": IndexDefinition(
        index_id="ribeira-territorial-development-index",
        name="Ribeira Territorial Development Index",
        description=(
            "Desenvolvimento territorial: PIB per capita, densidade demográfica "
            "como proxy de aglomeração urbana e escala populacional. Pesos e "
            "direções experimentais — ver docs/SCORING_METHODOLOGY.md."
        ),
        components=[
            IndexComponent("municipality_gdp_per_capita", "PIB per capita", 0.40, unit="BRL"),
            IndexComponent(
                "population_density",
                "Densidade demográfica (proxy de aglomeração urbana)",
                0.30,
                unit="persons/km2",
            ),
            IndexComponent("population_estimate", "População estimada (escala)", 0.30, unit="persons"),
        ],
    ),
    "ribeira-tourism-index": IndexDefinition(
        index_id="ribeira-tourism-index",
        name="Ribeira Tourism Index",
        description=(
            "Oferta turística registrada (Cadastur) por 1.000 habitantes: total, "
            "hospedagem e alimentação. Só mede OFERTA registrada — não é demanda, "
            "ocupação nem satisfação. Depende da ingestão Cadastur do Hub."
        ),
        components=[
            IndexComponent(
                "registered_tourism_providers_per_1000",
                "Prestadores turísticos por 1.000 habitantes",
                0.50,
                kind="derived",
                unit="providers/1000 residents",
            ),
            IndexComponent(
                "registered_accommodation_providers_per_1000",
                "Prestadores de hospedagem por 1.000 habitantes",
                0.25,
                kind="derived",
                unit="providers/1000 residents",
            ),
            IndexComponent(
                "registered_food_service_providers_per_1000",
                "Prestadores de alimentação por 1.000 habitantes",
                0.25,
                kind="derived",
                unit="providers/1000 residents",
            ),
        ],
    ),
    "ribeira-education-index": IndexDefinition(
        index_id="ribeira-education-index",
        name="Ribeira Education Index",
        description=(
            "Desenvolvimento educacional: matrículas, IDEB e ensino superior. "
            "HOJE SEMPRE INDISPONÍVEL: zero indicadores educacionais no catálogo "
            "do Hub (conector INEP existe, mas não publicado)."
        ),
        components=[
            IndexComponent(
                "school_enrollment", "Matrículas (educação básica)", 0.30,
                required_sources=["INEP (Censo Escolar)"],
            ),
            IndexComponent("ideb", "IDEB", 0.40, required_sources=["INEP (IDEB)"]),
            IndexComponent(
                "higher_education_enrollment", "Matrículas (educação superior)", 0.30,
                required_sources=["INEP (Censo da Educação Superior)", "e-MEC"],
            ),
        ],
    ),
    "ribeira-sustainability-index": IndexDefinition(
        index_id="ribeira-sustainability-index",
        name="Ribeira Sustainability Index",
        description=(
            "Sustentabilidade territorial: cobertura vegetal, saneamento e "
            "recursos hídricos. HOJE SEMPRE INDISPONÍVEL: zero indicadores "
            "ambientais no catálogo do Hub."
        ),
        components=[
            IndexComponent(
                "vegetation_cover", "Cobertura vegetal", 0.30,
                required_sources=["MapBiomas"],
            ),
            IndexComponent(
                "sanitation_coverage", "Saneamento (água e esgoto)", 0.35,
                required_sources=["SNIS"],
            ),
            IndexComponent(
                "water_resources", "Recursos hídricos", 0.35,
                required_sources=["ANA", "SNIS"],
            ),
        ],
    ),
    "ribeira-business-index": IndexDefinition(
        index_id="ribeira-business-index",
        name="Ribeira Business Index",
        description=(
            "Ecossistema empresarial: nº de empresas, formalização e maturidade "
            "digital. HOJE SEMPRE INDISPONÍVEL: nenhuma fonte empresarial no "
            "catálogo do Hub (CNPJ/RAIS e Ribeira Readiness pendentes)."
        ),
        components=[
            IndexComponent(
                "number_of_businesses", "Quantidade de empresas", 0.40,
                required_sources=["Receita Federal (CNPJ)", "RAIS"],
            ),
            IndexComponent(
                "formalization_rate", "Formalização empresarial", 0.30,
                required_sources=["Receita Federal (CNPJ)", "RAIS"],
            ),
            IndexComponent(
                "digital_maturity_index", "Maturidade digital agregada", 0.30,
                required_sources=["Ribeira Readiness"],
            ),
        ],
    ),
}


def get_index(index_id: str) -> IndexDefinition | None:
    return INDEX_CATALOG.get(index_id)


def list_indices() -> list[IndexDefinition]:
    return list(INDEX_CATALOG.values())
