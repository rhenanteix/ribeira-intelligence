"""Schemas Pydantic v2 (contratos de API do Intelligence)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class SourceInfo(BaseModel):
    """Origem dos dados — todo dado territorial carrega sua fonte."""

    source: str = "ribeira-data-hub"
    dataset: str | None = None
    retrieved_at: datetime | None = None


class IndicatorValue(BaseModel):
    """Um indicador: valor ausente é null + status, nunca 0 inventado."""

    indicator: str
    municipality_code: str
    value: float | int | str | None = None
    unit: str | None = None
    reference_period: str | None = None
    updated_at: str | None = None
    source: str | None = None
    status: str = Field(default="available", description="available | unavailable | stale | partial")
    reason: str | None = None
    required_sources: list[str] | None = None


class MunicipalitySummary(BaseModel):
    ibge_code: str
    name: str | None = None
    uf: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class MunicipalityListResponse(BaseModel):
    items: list[MunicipalitySummary]
    count: int
    source: SourceInfo


class MunicipalityProfile(BaseModel):
    ibge_code: str
    name: str | None = None
    uf: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    indicators: list[IndicatorValue] = Field(default_factory=list)
    indicators_available: int = 0
    indicators_unavailable: int = 0
    source: SourceInfo


class IndicatorListResponse(BaseModel):
    municipality_code: str
    indicators: list[IndicatorValue]
    count: int
    source: SourceInfo


class HistoryPoint(BaseModel):
    period: str | None = None
    value: float | int | None = None


class HistoryResponse(BaseModel):
    municipality_code: str
    indicator: str
    points: list[HistoryPoint] = Field(default_factory=list)
    count: int = 0
    status: str = Field(default="available", description="available | empty | unavailable")
    source: SourceInfo


class AvailabilityItem(BaseModel):
    indicator: str
    status: str
    reason: str | None = None
    reference_period: str | None = None


class DataAvailabilityResponse(BaseModel):
    municipality_code: str
    total_indicators: int
    available: int
    unavailable: int
    coverage: float | None = Field(
        default=None, description="Fração de indicadores disponíveis (null se catálogo vazio)."
    )
    items: list[AvailabilityItem] = Field(default_factory=list)
    checked_at: datetime
    source: SourceInfo


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str
    version: str


class ComponentStatus(BaseModel):
    status: str
    detail: str | None = None
    latency_ms: float | None = None


class ReadinessResponse(BaseModel):
    status: str = Field(description="ready | degraded | not_ready")
    components: dict[str, ComponentStatus]


class IntegrationStatusResponse(BaseModel):
    data_hub_base_url: str
    reachable: bool
    status: str | None = None
    latency_ms: float | None = None
    checked_at: datetime
    detail: str | None = None
    # Observabilidade (Fase 8): contadores do cliente do Data Hub.
    total_calls: int = 0
    error_count: int = 0
    recent_error_rate: float | None = None
    last_latency_ms: dict[str, float] = Field(default_factory=dict)


class RefreshResponse(BaseModel):
    run_id: str
    status: str
    municipalities: list[str]
    snapshots_written: int
    started_at: datetime
    finished_at: datetime | None = None


# --- Fase 2: analytics, benchmark, econômico e territorial aprofundado -------


class TrendInfo(BaseModel):
    direction: str = Field(description="crescente | decrescente | estável | insufficient_data")
    slope_per_period: float | None = None
    r_squared: float | None = None


class SeriesStatistics(BaseModel):
    count: int = 0
    mean: float | None = None
    median: float | None = None
    std: float | None = None
    variance: float | None = None
    min: float | None = None
    max: float | None = None
    p25: float | None = None
    p50: float | None = None
    p75: float | None = None


class SeriesAnalysis(BaseModel):
    """Análise de uma série histórica, com metodologia e limitações explícitas."""

    indicator: str
    unit: str | None = None
    methodology: str
    observations: int
    missing_points: int = 0
    period_start: str | None = None
    period_end: str | None = None
    statistics: SeriesStatistics
    absolute_change: float | None = None
    percent_change: float | None = None
    cumulative_growth: float | None = None
    cagr: float | None = None
    moving_average: list[float | None] = Field(default_factory=list)
    outlier_indices: list[int] = Field(default_factory=list)
    trend: TrendInfo
    limitations: list[str] = Field(default_factory=list)


class UnavailableIndicator(BaseModel):
    code: str
    name: str | None = None
    status: str = "unavailable"
    reason: str | None = None
    required_sources: list[str] = Field(default_factory=list)
    note: str | None = None


class BenchmarkRequest(BaseModel):
    municipalities: list[str] = Field(
        min_length=1, max_length=50, description="Códigos IBGE com 7 dígitos (máx. 50)"
    )
    indicators: list[str] = Field(
        min_length=1, max_length=50, description="Códigos de indicador do catálogo do Hub (máx. 50)"
    )
    reference_year: int | None = Field(default=None, ge=1900, le=2100)
    normalization: str = Field(default="none", description="none | min_max | z_score")


class BenchmarkIndicatorResult(BaseModel):
    indicator: str
    unit: str | None = None
    reference_period: str | None = None
    values: dict[str, float | None] = Field(default_factory=dict)
    normalized_values: dict[str, float | None] | None = None
    ranking: list[str] | None = Field(default=None, description="IBGEs ordenados do maior para o menor valor")
    percentiles: dict[str, float | None] = Field(default_factory=dict)
    regional_mean: float | None = None
    deviations_from_mean: dict[str, float | None] = Field(default_factory=dict)
    per_capita_values: dict[str, float | None] | None = None
    status: str = Field(description="available | partial | unavailable | incompatible_periods")
    reason: str | None = None
    limitations: list[str] = Field(default_factory=list)


class BenchmarkResponse(BaseModel):
    municipalities: list[str]
    indicators: list[BenchmarkIndicatorResult]
    reference_year: int | None = None
    normalization: str = "none"
    methodology: str
    source: SourceInfo


class RankingEntry(BaseModel):
    ibge_code: str
    rank: int
    value: float | None = None
    percentile: float | None = None
    deviation_from_mean: float | None = None


class RankingsResponse(BaseModel):
    indicator: str
    reference_period: str | None = None
    entries: list[RankingEntry] = Field(default_factory=list)
    methodology: str
    status: str = "available"
    reason: str | None = None
    source: SourceInfo


class SectorShare(BaseModel):
    sector: str
    indicator: str
    value: float | None = None
    share_percent: float | None = None
    reference_period: str | None = None


class EconomicOverviewResponse(BaseModel):
    ibge_code: str
    indicators: list[IndicatorValue] = Field(default_factory=list)
    gdp: float | None = None
    gdp_per_capita: float | None = None
    population: float | None = None
    sector_shares: list[SectorShare] = Field(default_factory=list)
    hhi: float | None = Field(default=None, description="Índice de Herfindahl-Hirschman (0-10000) sobre o VAB setorial")
    hhi_interpretation: str | None = None
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class UnavailableSectionResponse(BaseModel):
    """Seção sem dados reais: informa o que falta, nunca inventa valores."""

    ibge_code: str
    status: str = "unavailable"
    indicators: list[IndicatorValue] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


class EconomicTrendsResponse(BaseModel):
    ibge_code: str
    analyses: list[SeriesAnalysis] = Field(default_factory=list)
    correlation_gdp_population: dict | None = Field(
        default=None,
        description="Correlação entre PIB e população (Pearson/Spearman) — NÃO implica causalidade.",
    )
    source: SourceInfo


class Opportunity(BaseModel):
    id: str
    category: str
    title: str
    description: str
    evidence: list[str] = Field(default_factory=list)
    indicators: list[str] = Field(default_factory=list)
    priority: str = Field(description="low | medium — nunca recomendação categórica de investimento")
    limitations: list[str] = Field(default_factory=list)


class EconomicOpportunitiesResponse(BaseModel):
    ibge_code: str
    opportunities: list[Opportunity] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


class TerritorialDiagnosis(BaseModel):
    ibge_code: str
    name: str | None = None
    uf: str | None = None
    population_evolution: SeriesAnalysis | None = None
    gdp_evolution: SeriesAnalysis | None = None
    density: float | None = None
    economy_snapshot: EconomicOverviewResponse | None = None
    gaps: list[UnavailableIndicator] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


class RegionOverviewResponse(BaseModel):
    region_id: str
    name: str
    municipalities: list[str]
    municipalities_with_data: int = 0
    indicators: list[BenchmarkIndicatorResult] = Field(default_factory=list)
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


# --- Fase 3: turismo, empresas e lacunas ---------------------------------------


class ProviderCategory(BaseModel):
    """Uma categoria da oferta turística registrada (Cadastur)."""

    indicator: str
    category: str
    value: float | None = None
    share_percent: float | None = Field(
        default=None, description="Participação no total de prestadores registrados (null se total ausente)."
    )
    per_1000_residents: float | None = None
    per_km2: float | None = Field(default=None, description="Prestadores por km² (Fase 6, com a área da geometria).")
    reference_period: str | None = None
    status: str = "available"


class TourismOverviewResponse(BaseModel):
    ibge_code: str
    indicators: list[IndicatorValue] = Field(default_factory=list)
    total_providers: float | None = None
    providers_per_1000_residents: float | None = None
    categories: list[ProviderCategory] = Field(default_factory=list)
    registered_providers_detail: int | None = Field(
        default=None, description="Nº de linhas em silver.tourism_providers no Hub (null se o endpoint não respondeu)."
    )
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class TourismSupplyResponse(BaseModel):
    ibge_code: str
    categories: list[ProviderCategory] = Field(default_factory=list)
    total_providers: float | None = None
    providers_per_1000_residents: float | None = None
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class TourismDemandResponse(BaseModel):
    """Demanda turística: observada, digital e fluxo registrado — três coisas diferentes.

    Sem fonte de demanda no catálogo, todos os valores são null + unavailable.
    Buscas/cliques nunca são tratados como visitas realizadas.
    """

    ibge_code: str
    status: str = "unavailable"
    observed_demand: float | None = None
    digital_interest: float | None = None
    registered_flow: float | None = None
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class TourismSeasonalityResponse(BaseModel):
    ibge_code: str
    indicator: str = "registered_tourism_providers"
    status: str = Field(description="available | unavailable")
    analysis: SeriesAnalysis | None = None
    peak_period: str | None = None
    trough_period: str | None = None
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class TourismAccommodationResponse(BaseModel):
    ibge_code: str
    providers: float | None = None
    per_1000_residents: float | None = None
    share_percent: float | None = None
    reference_period: str | None = None
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class TourismOpportunitiesResponse(BaseModel):
    ibge_code: str
    opportunities: list[Opportunity] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


class BusinessOverviewResponse(BaseModel):
    ibge_code: str
    sector_shares: list[SectorShare] = Field(default_factory=list)
    hhi: float | None = None
    hhi_interpretation: str | None = None
    gdp: float | None = None
    population: float | None = None
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class BusinessMarketGapsResponse(BaseModel):
    ibge_code: str
    gaps: list[Opportunity] = Field(default_factory=list)
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class GapDimension(BaseModel):
    """Uma dimensão da inteligência: o que existe e o que falta."""

    dimension: str
    available: list[str] = Field(default_factory=list)
    missing: list[UnavailableIndicator] = Field(default_factory=list)
    coverage: float | None = Field(default=None, description="Fração de indicadores da dimensão com dados (null se sem indicadores).")
    priority_sources: list[str] = Field(default_factory=list)


class GapAnalysisResponse(BaseModel):
    ibge_code: str
    dimensions: list[GapDimension] = Field(default_factory=list)
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


# --- Fase 4: insights e oportunidades ----------------------------------------


class EvidenceItem(BaseModel):
    """Uma evidência de insight/oportunidade: valor observado + fonte, rastreável."""

    indicator: str | None = None
    description: str
    value: float | int | str | None = None
    reference_period: str | None = None
    source: str = "ribeira-data-hub"


class InsightResponse(BaseModel):
    id: str
    municipality_code: str
    category: str = Field(description="economic | tourism | territorial | business | education | environmental")
    type: str = Field(
        description="growth | decline | trend | opportunity | attention | concentration | significant_change | information_gap | stability | anomaly"
    )
    rule_id: str
    rule_version: str
    version: int = 1
    title: str
    description: str
    severity: str = Field(description="low | medium | high")
    indicator_id: str | None = None
    reference_period: str | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    status: str = Field(description="active | superseded | expired")
    generated_at: datetime
    expires_at: datetime | None = None


class InsightListResponse(BaseModel):
    items: list[InsightResponse] = Field(default_factory=list)
    count: int = 0
    methodology: str
    note: str | None = Field(
        default=None, description="Aviso quando não há insights (ex.: geração ainda não rodada)."
    )
    source: SourceInfo


class GenerateRequest(BaseModel):
    municipalities: list[str] | None = Field(
        default=None,
        max_length=50,
        description="Códigos IBGE com 7 dígitos; padrão: Registro e Eldorado (máx. 50)",
    )


class GenerateResponse(BaseModel):
    run_id: str
    status: str
    municipalities: list[str]
    insights_generated: int = 0
    insights_superseded: int = 0
    insights_expired: int = 0
    opportunities_generated: int = 0
    opportunities_superseded: int = 0
    opportunities_expired: int = 0
    limitations: list[str] = Field(default_factory=list)
    started_at: datetime
    finished_at: datetime | None = None


class OpportunityRecord(BaseModel):
    """Oportunidade territorial: hipótese com evidências — nunca ordem de investimento."""

    id: str
    municipality_code: str
    category: str = Field(
        description="tourism | economic_development | entrepreneurship | education | qualification | digital_transformation | infrastructure | sustainability"
    )
    rule_id: str
    rule_version: str
    version: int = 1
    title: str
    description: str
    evidence: list[EvidenceItem] = Field(default_factory=list)
    related_indicators: list[str] = Field(default_factory=list)
    potentially_benefited_entities: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    priority: str = Field(description="low | medium — nunca recomendação categórica de investimento")
    criteria_used: str
    status: str = Field(description="active | superseded | expired")
    generated_at: datetime
    expires_at: datetime | None = None


class OpportunityListResponse(BaseModel):
    items: list[OpportunityRecord] = Field(default_factory=list)
    count: int = 0
    methodology: str
    unavailable: list[UnavailableIndicator] = Field(
        default_factory=list, description="Categorias de oportunidade sem evidência suficiente para gerar."
    )
    note: str | None = None
    source: SourceInfo


# --- Fase 5: educação e meio ambiente -----------------------------------------
# Nenhuma das duas dimensões tem indicador no catálogo do Hub (ver
# docs/EDUCATION_INTELLIGENCE.md e docs/ENVIRONMENTAL_INTELLIGENCE.md): os
# endpoints retornam disponibilidade/cobertura e o que falta — nunca valor
# inventado. A única exceção é o overview ambiental, que traz contexto
# territorial real (geometria/área/vizinhos) do router geospatial do Hub.


class EducationOverviewResponse(BaseModel):
    """Panorama educacional: hoje, contexto populacional real + lacuna documentada."""

    ibge_code: str
    status: str = Field(description="unavailable — nenhum indicador educacional no catálogo do Hub")
    population: IndicatorValue | None = Field(
        default=None, description="População estimada (IBGE) — contexto, não dado educacional."
    )
    education_coverage: float = Field(
        default=0.0, description="Fração de indicadores educacionais previstos com dados no Hub (hoje 0)."
    )
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    priority_sources: list[str] = Field(default_factory=list)
    rota_universitaria: dict[str, Any] = Field(
        default_factory=dict,
        description="Contrato esperado da integração futura com a Rota Universitária (sem dados consumidos ainda).",
    )
    source: SourceInfo


class EducationSkillsGapResponse(BaseModel):
    """Lacuna de qualificação: só existe se houver oferta E demanda.

    Sem um dos lados, os dois lados são null + unavailable com o motivo
    explícito — nunca um gap estimado a partir de um lado só.
    """

    ibge_code: str
    status: str = Field(description="unavailable — oferta e/ou demanda sem fonte")
    supply_side: dict[str, Any] = Field(
        default_factory=dict, description="Oferta de formação: status, indicadores e fontes."
    )
    demand_side: dict[str, Any] = Field(
        default_factory=dict, description="Demanda profissional: status, indicadores e fontes."
    )
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class SpatialIndicatorValue(BaseModel):
    """Um indicador espacial do Hub (gold.spatial_indicators) — pode vir vazio."""

    indicator_code: str
    reference_period: str | None = None
    value: float | None = None
    unit: str | None = None
    methodology: str | None = None


class EnvironmentalOverviewResponse(BaseModel):
    """Panorama ambiental: contexto territorial real + indicadores indisponíveis.

    A geometria (área, centróide, bbox, vizinhos) é dado territorial real do
    Hub — NÃO é diagnóstico ambiental. Sem indicadores ambientais, nenhum
    diagnóstico conclusivo é produzido.
    """

    ibge_code: str
    status: str = Field(description="partial — contexto territorial disponível, indicadores ambientais indisponíveis")
    area_km2: float | None = Field(default=None, description="Área territorial (geometria do Hub; null se indisponível).")
    centroid: dict[str, Any] | None = None
    bbox: dict[str, Any] | None = None
    neighbors: list[dict[str, Any]] = Field(default_factory=list)
    spatial_indicators: list[SpatialIndicatorValue] = Field(default_factory=list)
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    priority_sources: list[str] = Field(default_factory=list)
    source: SourceInfo


# --- Fase 6: scoring e geoespacial ------------------------------------------
# Índices compostos 0–100 (só os com cobertura mínima ponderada de 60% são
# calculados; os demais retornam score null + unavailable). GeoJSON em
# EPSG:4326; o backend não renderiza mapas.


class ScoreComponentResult(BaseModel):
    """Um componente de um índice: valor bruto, normalizado e contribuição."""

    indicator: str
    label: str
    weight: float
    direction: str = Field(description="higher_is_better | lower_is_better")
    kind: str = Field(description="indicator | derived")
    raw_value: float | None = None
    normalized_value: float | None = Field(default=None, description="Min-max 0–1 sobre a região (null se indisponível).")
    contribution_points: float | None = Field(default=None, description="Pontos do score 0–100 vindos deste componente.")
    unit: str | None = None
    reference_period: str | None = None
    reference_values_count: int = Field(default=0, description="Municípios da região com valor para normalizar.")
    status: str = Field(description="available | unavailable")
    reason: str | None = None


class IndexScoreResponse(BaseModel):
    ibge_code: str
    index_id: str
    name: str
    score: float | None = Field(default=None, description="Índice 0–100 (null se não calculado).")
    status: str = Field(description="available | unavailable")
    coverage: float | None = Field(default=None, description="Cobertura ponderada 0–1 dos componentes.")
    components: list[ScoreComponentResult] = Field(default_factory=list)
    methodology_version: str
    methodology: str
    reference_region: str
    reference_municipalities: int = Field(default=0, description="Municípios da região com dados usados na normalização.")
    reference_period: str | None = None
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class ScoresListResponse(BaseModel):
    ibge_code: str
    indices: list[IndexScoreResponse] = Field(default_factory=list)
    source: SourceInfo


class ScoreCatalogEntry(BaseModel):
    index_id: str
    name: str
    description: str
    methodology_version: str
    reference_region: str
    min_coverage: float
    min_reference_values: int
    scale: list[float] = Field(default=[0.0, 100.0])
    components: list[dict[str, Any]] = Field(default_factory=list)


class ScoreCatalogResponse(BaseModel):
    indices: list[ScoreCatalogEntry] = Field(default_factory=list)
    reference_region: dict[str, Any] = Field(default_factory=dict)
    methodology: str
    source: SourceInfo


class ScoreMethodologyResponse(BaseModel):
    index_id: str
    name: str
    description: str
    methodology_version: str
    reference_region: str
    min_coverage: float
    min_reference_values: int
    normalization: str
    scale: list[float] = Field(default=[0.0, 100.0])
    weights_experimental: str
    components: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


class CalculateScoresRequest(BaseModel):
    municipalities: list[str] | None = Field(
        default=None, description="Códigos IBGE com 7 dígitos; padrão: Registro e Eldorado"
    )
    index_ids: list[str] | None = Field(default=None, description="IDs dos índices; padrão: todos")


class CalculateScoresResponse(BaseModel):
    run_id: str
    status: str
    municipalities: list[str]
    calculated: list[str] = Field(default_factory=list, description="município:índice calculados")
    unavailable: list[str] = Field(default_factory=list, description="município:índice não calculados (cobertura)")
    limitations: list[str] = Field(default_factory=list)
    started_at: datetime
    finished_at: datetime | None = None


class GeoFeature(BaseModel):
    type: str = "Feature"
    geometry: dict[str, Any] | None = None
    properties: dict[str, Any] = Field(default_factory=dict)


class GeoFeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[GeoFeature] = Field(default_factory=list)
    crs: str = "EPSG:4326"


class BoundariesResponse(BaseModel):
    ibge_code: str
    name: str | None = None
    uf: str | None = None
    area_km2: float | None = None
    crs: str = "EPSG:4326"
    geojson: GeoFeatureCollection
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


class PointOfInterest(BaseModel):
    name: str | None = None
    category: str | None = None
    municipality_code: str
    latitude: float | None = None
    longitude: float | None = None
    has_coordinates: bool = False


class PointsOfInterestResponse(BaseModel):
    ibge_code: str
    status: str = Field(description="available | unavailable (sem prestadores no Hub)")
    points: list[PointOfInterest] = Field(default_factory=list)
    georeferenced_count: int = 0
    providers_without_coordinates: int = 0
    geojson: GeoFeatureCollection
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class GeoDensityResponse(BaseModel):
    ibge_code: str
    area_km2: float | None = None
    population: float | None = None
    density_per_km2: float | None = Field(default=None, description="População / área da geometria.")
    population_density_indicator: float | None = Field(default=None, description="Indicador population_density do Hub (censo).")
    population_density_reference_period: str | None = None
    providers_per_km2: float | None = None
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


class GeoServicesResponse(BaseModel):
    ibge_code: str
    area_km2: float | None = None
    total_providers: float | None = None
    categories: list[ProviderCategory] = Field(default_factory=list)
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    unavailable: list[UnavailableIndicator] = Field(default_factory=list)
    source: SourceInfo


class HeatmapPoint(BaseModel):
    ibge_code: str
    name: str | None = None
    centroid: dict[str, float] | None = Field(default=None, description="{longitude, latitude} (EPSG:4326).")
    weight: float | None = None
    weight_metric: str
    reference_period: str | None = None


class HeatmapResponse(BaseModel):
    ibge_code: str
    weight_metric: str
    weight_description: str | None = None
    points: list[HeatmapPoint] = Field(default_factory=list)
    municipalities_with_data: int = 0
    municipalities_without_data: list[str] = Field(default_factory=list)
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


class GeoCoverageEntry(BaseModel):
    ibge_code: str
    name: str | None = None
    has_geometry: bool = False
    area_km2: float | None = None


class GeoCoverageResponse(BaseModel):
    ibge_code: str
    region_id: str
    region_name: str
    municipalities_total: int = 0
    municipalities_with_geometry: int = 0
    coverage: float | None = Field(default=None, description="Fração da região com geometria carregada.")
    entries: list[GeoCoverageEntry] = Field(default_factory=list)
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    source: SourceInfo


# --- Fase 7: forecast e reports ------------------------------------------------


class ForecastPoint(BaseModel):
    """Um ponto de série: observado (kind omitido) ou previsto (kind='predicted')."""

    period: str
    value: float | None = None
    lower: float | None = Field(default=None, description="Limite inferior do intervalo (~95%).")
    upper: float | None = Field(default=None, description="Limite superior do intervalo (~95%).")
    kind: str | None = Field(default=None, description="'observed' ou 'predicted'.")


class BacktestMetrics(BaseModel):
    method: str
    train_size: int
    test_size: int
    mae: float | None = None
    rmse: float | None = None
    mape: float | None = Field(default=None, description="Null quando algum real do teste é 0.")


class ForecastResponse(BaseModel):
    id: str
    municipality_code: str
    indicator_id: str
    method: str = Field(description="naive | moving_average | linear | exponential_smoothing | arima")
    model_version: str
    horizon: int
    status: str = Field(description="completed | ineligible")
    observed: list[ForecastPoint] = Field(default_factory=list)
    predicted: list[ForecastPoint] = Field(default_factory=list)
    backtest: BacktestMetrics | None = None
    ineligibility_reason: str | None = None
    methodology: str
    limitations: list[str] = Field(default_factory=list)
    generated_at: datetime


class ForecastGenerateRequest(BaseModel):
    municipalities: list[str] | None = Field(
        default=None, description="Códigos IBGE com 7 dígitos; padrão: Registro e Eldorado"
    )
    indicator_id: str = Field(description="Código do indicador no catálogo do Hub")
    horizon: int = Field(default=3, ge=1, le=10, description="Passos à frente (anos ou meses, conforme a série)")
    method: str | None = Field(
        default=None,
        description="Método forçado; sem ele, o melhor por backtest (menor RMSE). arima sempre inelegível hoje.",
    )


class ForecastGenerateItem(BaseModel):
    forecast_id: str
    municipality_code: str
    indicator_id: str
    method: str
    status: str
    ineligibility_reason: str | None = None


class ForecastGenerateResponse(BaseModel):
    run_id: str
    status: str
    municipalities: list[str]
    indicator_id: str
    forecasts: list[ForecastGenerateItem] = Field(default_factory=list)
    started_at: datetime
    finished_at: datetime | None = None


class ForecastListResponse(BaseModel):
    items: list[ForecastResponse] = Field(default_factory=list)
    count: int = 0
    methodology: str
    forecastable_indicators: list[dict] = Field(
        default_factory=list, description="Indicadores projetáveis hoje, com métodos elegíveis."
    )
    note: str | None = None
    source: SourceInfo


class ReportTemplate(BaseModel):
    template_id: str
    title: str
    description: str
    dimensions: list[str] = Field(default_factory=list)
    requires_data: bool = Field(
        description="False quando o template sai como relatório de lacunas sem dados."
    )


class ReportGenerateRequest(BaseModel):
    template_id: str = Field(description="Id de um template de GET /api/v1/reports/templates")
    municipality_code: str | None = Field(default=None, description="Código IBGE com 7 dígitos")
    municipalities: list[str] | None = Field(
        default=None, max_length=50, description="Para o comparativo regional; padrão: Vale do Ribeira (máx. 50)"
    )


class ReportResponse(BaseModel):
    id: str
    template_id: str
    title: str
    municipality_code: str | None = None
    municipalities: list[str] = Field(default_factory=list)
    status: str = Field(description="pending | processing | completed | failed")
    content: dict | None = Field(default=None, description="JSON estruturado (só quando completed).")
    coverage: float | None = Field(default=None, description="Fração de seções com dados reais.")
    limitations: list[str] = Field(default_factory=list)
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


class ReportStatusResponse(BaseModel):
    id: str
    template_id: str
    status: str
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None
