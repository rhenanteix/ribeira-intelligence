"""Scoring Engine — serviço: busca dados no Hub e calcula os índices (Fase 6).

Fluxo por município: uma chamada de indicadores por município da região de
referência (Vale do Ribeira, 22 códigos — com cache do cliente) e, a partir
das últimas observações, os componentes de cada índice. Valores derivados:
diversificação setorial (1 − HHI/10000, sobre o VAB) e prestadores por 1.000
habitantes (Cadastur / população estimada). Municípios da região sem dados
são ignorados na normalização e contados — nunca preenchidos com valor
inventado.

Leitura (GET) calcula ao vivo a partir do Hub; ``POST /scores/calculate``
persiste o resultado em ``score_results`` (upsert por município+índice).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ...clients.data_hub.client import DataHubClient
from ...core.exceptions import DataHubError, IntelligenceError
from ...domain.entities import validate_ibge_code
from ...domain.indicators import (
    GVA_INDICATORS,
    get_indicator_meta,
    get_unavailable_meta,
)
from ...schemas import (
    IndexScoreResponse,
    ScoreCatalogResponse,
    ScoreComponentResult,
    ScoreMethodologyResponse,
    SourceInfo,
    UnavailableIndicator,
)
from ..normalize import extract_list, parse_indicator
from ..territorial.regions import REGIONS, region_codes
from . import engine
from .catalog import (
    METHODOLOGY_VERSION,
    MIN_COVERAGE,
    MIN_REFERENCE_VALUES,
    REFERENCE_REGION_ID,
    IndexDefinition,
    get_index,
    list_indices,
)

METHODOLOGY_SCORING = (
    "Índices compostos 0–100 a partir dos indicadores do Ribeira Data Hub. "
    "Cada componente é normalizado por min-max sobre a região de referência "
    "(Vale do Ribeira, 22 municípios) e ponderado por pesos experimentais "
    "versionados (metodologia 2026-12-05-v1). Cobertura mínima ponderada de "
    "60%: abaixo dela o índice não é calculado. Direção desejável e pesos em "
    "docs/SCORING_METHODOLOGY.md. Valores monetários nominais, sem deflação."
)

_GVA_SECTOR_NAMES = {
    "agriculture_gva": "Agropecuária",
    "industry_gva": "Indústria",
    "services_gva": "Serviços",
    "public_administration_gva": "Administração pública",
}

# Componentes derivados: indicador de origem -> função de cálculo.
_DERIVED_SOURCES: dict[str, list[str]] = {
    "gva_diversification": GVA_INDICATORS,
    "registered_tourism_providers_per_1000": ["registered_tourism_providers", "population_estimate"],
    "registered_accommodation_providers_per_1000": [
        "registered_accommodation_providers",
        "population_estimate",
    ],
    "registered_food_service_providers_per_1000": [
        "registered_food_service_providers",
        "population_estimate",
    ],
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _source() -> SourceInfo:
    return SourceInfo(source="ribeira-data-hub", retrieved_at=_now())


def _numeric(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def _hhi_from_gva(values: dict[str, float | None]) -> float | None:
    """HHI (0–10000) sobre as participações do VAB setorial."""
    present = {k: v for k, v in values.items() if v is not None}
    total = sum(present.values())
    if not present or total == 0:
        return None
    return sum((v / total * 100.0) ** 2 for v in present.values())


def _derived_value(
    derived_code: str, latest: dict[str, dict[str, Any]]
) -> tuple[float | None, str | None]:
    """Calcula um componente derivado a partir das últimas observações.

    ``latest``: indicador -> {"value": float|None, "reference_period": str|None}.
    Retorna (valor, período de referência) — (None, None) sem os insumos.
    """
    if derived_code == "gva_diversification":
        gva = {code: _numeric(latest.get(code, {}).get("value")) for code in GVA_INDICATORS}
        hhi = _hhi_from_gva(gva)
        if hhi is None:
            return None, None
        periods = [latest[c]["reference_period"] for c in GVA_INDICATORS if latest.get(c, {}).get("value") is not None]
        return round(1.0 - hhi / 10000.0, 4), max(periods) if periods else None
    if derived_code.endswith("_per_1000"):
        provider_code = derived_code[: -len("_per_1000")]
        providers = _numeric(latest.get(provider_code, {}).get("value"))
        population = _numeric(latest.get("population_estimate", {}).get("value"))
        if providers is None or population is None or population == 0:
            return None, None
        period = latest.get(provider_code, {}).get("reference_period")
        return round(providers / population * 1000.0, 4), period
    return None, None


async def _fetch_latest(
    client: DataHubClient, ibge_code: str
) -> dict[str, dict[str, Any]]:
    """Última observação por indicador de um município (maior período)."""
    payload = await client.get_municipality_indicators(ibge_code)
    latest: dict[str, dict[str, Any]] = {}
    for raw in extract_list(payload):
        parsed = parse_indicator(raw, ibge_code)
        code = parsed["indicator"]
        current = latest.get(code)
        if current is None or (parsed["reference_period"] or "") >= (current["reference_period"] or ""):
            latest[code] = {"value": parsed["value"], "reference_period": parsed["reference_period"]}
    return latest


async def _fetch_region(
    client: DataHubClient, region_id: str
) -> tuple[dict[str, dict[str, dict[str, Any]]], list[str]]:
    """Últimas observações de todos os municípios da região.

    Municípios sem resposta são ignorados e listados em ``missing`` — nunca
    preenchidos. O Hub fora (erro de rede) propaga como 502. Os fetches são
    paralelos (semáforo de 8): sequencial, um Hub fora faria cada município
    esgotar os retries antes do circuit-breaker abrir (~35 s no total).
    """
    import asyncio

    codes = region_codes(region_id)
    semaphore = asyncio.Semaphore(8)

    async def _one(code: str) -> tuple[str, dict[str, dict[str, Any]] | None]:
        async with semaphore:
            try:
                return code, await _fetch_latest(client, code)
            except DataHubError:
                return code, None

    region: dict[str, dict[str, dict[str, Any]]] = {}
    missing: list[str] = []
    for code, latest in await asyncio.gather(*[_one(c) for c in codes]):
        if latest is None:
            missing.append(code)
        else:
            region[code] = latest
    return region, missing


def _component_value(
    indicator: str, kind: str, latest: dict[str, dict[str, Any]]
) -> tuple[float | None, str | None]:
    if kind == "derived":
        return _derived_value(indicator, latest)
    entry = latest.get(indicator)
    if entry is None:
        return None, None
    return _numeric(entry.get("value")), entry.get("reference_period")


def _resolve_components(
    definition: IndexDefinition,
    target_latest: dict[str, dict[str, Any]],
    region: dict[str, dict[str, dict[str, Any]]],
) -> tuple[list[ScoreComponentResult], list[UnavailableIndicator], list[str]]:
    """Resolve cada componente: valor do alvo + normalização sobre a região."""
    components: list[ScoreComponentResult] = []
    unavailable: list[UnavailableIndicator] = []
    limitations: list[str] = []
    for comp in definition.components:
        target_value, target_period = _component_value(comp.indicator, comp.kind, target_latest)
        region_values: list[float] = []
        for code in region:
            value, _ = _component_value(comp.indicator, comp.kind, region[code])
            if value is not None:
                region_values.append(value)
        meta = get_indicator_meta(comp.indicator)
        if target_value is None:
            missing_meta = get_unavailable_meta(comp.indicator)
            unavailable.append(
                UnavailableIndicator(
                    code=comp.indicator,
                    name=missing_meta["name"] if missing_meta else (meta["name"] if meta else comp.label),
                    reason="not_in_data_hub_catalog" if missing_meta else "insufficient_source_data",
                    required_sources=list(comp.required_sources)
                    or ([str(s) for s in missing_meta["required_sources"]] if missing_meta else []),
                    note=missing_meta["note"] if missing_meta else None,
                )
            )
            components.append(
                ScoreComponentResult(
                    indicator=comp.indicator,
                    label=comp.label,
                    weight=comp.weight,
                    direction=comp.direction,
                    kind=comp.kind,
                    raw_value=None,
                    normalized_value=None,
                    contribution_points=None,
                    unit=comp.unit,
                    reference_period=None,
                    reference_values_count=len(region_values),
                    status="unavailable",
                    reason="insufficient_source_data",
                )
            )
            continue
        normalized = engine.normalize_value(target_value, region_values, comp.direction)
        if normalized is None:
            reason = (
                "insufficient_reference_data"
                if len(region_values) < MIN_REFERENCE_VALUES
                else "no_variation_in_reference_region"
            )
            limitations.append(
                f"Componente {comp.indicator}: sem normalização ({reason}; "
                f"{len(region_values)} município(s) da região com valor)."
            )
            components.append(
                ScoreComponentResult(
                    indicator=comp.indicator,
                    label=comp.label,
                    weight=comp.weight,
                    direction=comp.direction,
                    kind=comp.kind,
                    raw_value=target_value,
                    normalized_value=None,
                    contribution_points=None,
                    unit=comp.unit,
                    reference_period=target_period,
                    reference_values_count=len(region_values),
                    status="unavailable",
                    reason=reason,
                )
            )
            continue
        components.append(
            ScoreComponentResult(
                indicator=comp.indicator,
                label=comp.label,
                weight=comp.weight,
                direction=comp.direction,
                kind=comp.kind,
                raw_value=target_value,
                normalized_value=round(normalized, 4),
                contribution_points=None,  # preenchido após o score
                unit=comp.unit,
                reference_period=target_period,
                reference_values_count=len(region_values),
                status="available",
            )
        )
    return components, unavailable, limitations


async def compute_index(
    client: DataHubClient, ibge_code: str, definition: IndexDefinition
) -> IndexScoreResponse:
    """Calcula um índice para um município (ao vivo, a partir do Hub)."""
    validate_ibge_code(ibge_code)
    region, region_missing = await _fetch_region(client, REFERENCE_REGION_ID)
    target_latest = region.get(ibge_code)
    if target_latest is None:
        # O município-alvo pode não estar na região (ex.: fora do Vale) ou
        # ter falhado no fetch: tenta buscá-lo diretamente.
        try:
            target_latest = await _fetch_latest(client, ibge_code)
        except DataHubError:
            raise
        region[ibge_code] = target_latest
    components, unavailable, limitations = _resolve_components(definition, target_latest, region)
    if region_missing:
        limitations.append(
            f"{len(region_missing)} município(s) da região sem dados no Hub "
            f"({', '.join(region_missing)}): fora da normalização."
        )
    periods = [c.reference_period for c in components if c.reference_period]
    result = engine.compute_score(
        [
            {"indicator": c.indicator, "weight": c.weight, "normalized": c.normalized_value}
            for c in components
        ]
    )
    contributions = result["contributions"]
    components = [
        c.model_copy(update={"contribution_points": contributions.get(c.indicator)})
        if c.indicator in contributions
        else c
        for c in components
    ]
    if result["status"] == "unavailable" and result["reason"] == "insufficient_coverage":
        limitations.append(
            f"Cobertura ponderada {result['coverage']} abaixo do mínimo "
            f"{MIN_COVERAGE}: o índice não foi calculado."
        )
    return IndexScoreResponse(
        ibge_code=ibge_code,
        index_id=definition.index_id,
        name=definition.name,
        score=result["score"],
        status=result["status"],
        coverage=result["coverage"],
        components=components,
        methodology_version=METHODOLOGY_VERSION,
        methodology=METHODOLOGY_SCORING,
        reference_region=REFERENCE_REGION_ID,
        reference_municipalities=len(region),
        reference_period=max(periods) if periods else None,
        limitations=limitations,
        unavailable=unavailable,
        source=_source(),
    )


async def compute_all_indices(client: DataHubClient, ibge_code: str) -> list[IndexScoreResponse]:
    """Todos os índices de um município, com um único fetch da região."""
    validate_ibge_code(ibge_code)
    region, region_missing = await _fetch_region(client, REFERENCE_REGION_ID)
    target_latest = region.get(ibge_code)
    if target_latest is None:
        target_latest = await _fetch_latest(client, ibge_code)
        region[ibge_code] = target_latest
    results: list[IndexScoreResponse] = []
    for definition in list_indices():
        components, unavailable, limitations = _resolve_components(definition, target_latest, region)
        if region_missing:
            limitations.append(
                f"{len(region_missing)} município(s) da região sem dados no Hub "
                f"({', '.join(region_missing)}): fora da normalização."
            )
        periods = [c.reference_period for c in components if c.reference_period]
        result = engine.compute_score(
            [
                {"indicator": c.indicator, "weight": c.weight, "normalized": c.normalized_value}
                for c in components
            ]
        )
        contributions = result["contributions"]
        components = [
            c.model_copy(update={"contribution_points": contributions.get(c.indicator)})
            if c.indicator in contributions
            else c
            for c in components
        ]
        if result["status"] == "unavailable" and result["reason"] == "insufficient_coverage":
            limitations.append(
                f"Cobertura ponderada {result['coverage']} abaixo do mínimo "
                f"{MIN_COVERAGE}: o índice não foi calculado."
            )
        results.append(
            IndexScoreResponse(
                ibge_code=ibge_code,
                index_id=definition.index_id,
                name=definition.name,
                score=result["score"],
                status=result["status"],
                coverage=result["coverage"],
                components=components,
                methodology_version=METHODOLOGY_VERSION,
                methodology=METHODOLOGY_SCORING,
                reference_region=REFERENCE_REGION_ID,
                reference_municipalities=len(region),
                reference_period=max(periods) if periods else None,
                limitations=limitations,
                unavailable=unavailable,
                source=_source(),
            )
        )
    return results


def get_catalog() -> ScoreCatalogResponse:
    region = REGIONS[REFERENCE_REGION_ID]
    return ScoreCatalogResponse(
        indices=[
            {
                "index_id": d.index_id,
                "name": d.name,
                "description": d.description,
                "methodology_version": METHODOLOGY_VERSION,
                "reference_region": REFERENCE_REGION_ID,
                "min_coverage": MIN_COVERAGE,
                "min_reference_values": MIN_REFERENCE_VALUES,
                "scale": [0.0, 100.0],
                "components": [c.to_dict() for c in d.components],
            }
            for d in list_indices()
        ],
        reference_region={
            "id": region["id"],
            "name": region["name"],
            "municipalities": len(region["municipalities"]),
        },
        methodology=METHODOLOGY_SCORING,
        source=_source(),
    )


def get_methodology(index_id: str) -> ScoreMethodologyResponse:
    definition = get_index(index_id)
    if definition is None:
        raise IntelligenceError(
            f"Índice desconhecido: {index_id!r}.",
            code="index_not_found",
            status_code=404,
        )
    return ScoreMethodologyResponse(
        index_id=definition.index_id,
        name=definition.name,
        description=definition.description,
        methodology_version=METHODOLOGY_VERSION,
        reference_region=REFERENCE_REGION_ID,
        min_coverage=MIN_COVERAGE,
        min_reference_values=MIN_REFERENCE_VALUES,
        normalization=(
            "Min-max sobre os valores mais recentes dos municípios da região de "
            "referência (Vale do Ribeira, 22 municípios): normalizado = "
            "(valor − mínimo) / (máximo − mínimo). Componentes com direção "
            "'lower_is_better' usam 1 − min-max. Score = 100 × Σ(peso × "
            "normalizado) / Σ(pesos disponíveis). Pesos renormalizados sobre os "
            "componentes disponíveis; cobertura ponderada mínima de 60%."
        ),
        scale=[0.0, 100.0],
        weights_experimental=(
            "Os pesos são EXPERIMENTAIS e configuráveis (catalog.py, versão de "
            "metodologia 2026-12-05-v1): não são verdades científicas. Qualquer "
            "mudança de peso exige nova versão de metodologia para preservar a "
            "comparabilidade temporal."
        ),
        components=[c.to_dict() for c in definition.components],
        limitations=[
            "Índices são RELATIVOS à região de referência: 0 e 100 são o pior e o melhor da região, não absolutos.",
            "Valores monetários nominais, sem deflação.",
            "Componentes de períodos de referência diferentes são combinados com o período registrado por componente.",
            "Educação, sustentabilidade e empresas não têm indicadores reais no catálogo do Hub: esses índices ficam indisponíveis até as fontes serem publicadas.",
        ],
        source=_source(),
    )
