"""Benchmark Engine — comparação territorial (Fase 2).

Compara municípios usando séries históricas do Data Hub (endpoint verificado
``GET /api/v1/indicators/{code}/history``). Não usa o endpoint de compare do
Hub: a resposta dele não tem contrato documentado no código, e a comparação
local deixa metodologia, período e limitações explícitos.

Regras:
- só indicadores numéricos do catálogo real; geometrias são incompatíveis;
- indicadores fora do catálogo viram ``unavailable`` com fontes necessárias;
- ranking só quando todos os valores comparados são do MESMO período;
  períodos diferentes => status ``incompatible_periods`` e sem ranking;
- per capita só para ``municipality_gdp`` (dividido pela estimativa
  populacional do mesmo período), quando disponível.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from ...clients.data_hub.client import DataHubClient
from ...core.exceptions import IntelligenceError
from ...domain.entities import validate_ibge_code
from ...domain.indicators import (
    NUMERIC_INDICATOR_CODES,
    REAL_INDICATOR_CODES,
    get_indicator_meta,
    get_unavailable_meta,
)
from ...schemas import (
    BenchmarkIndicatorResult,
    BenchmarkResponse,
    RankingEntry,
    RankingsResponse,
    SourceInfo,
)
from ..analytics import normalize_minmax, zscores
from ..normalize import extract_list, parse_history_point

METHODOLOGY_BENCHMARK = (
    "Comparação territorial a partir das séries históricas do Ribeira Data Hub. "
    "Período de referência: ano informado ou o período comum mais recente entre "
    "os municípios. Ranking só é calculado sobre valores do mesmo período e da "
    "mesma unidade. Normalização min-max ou z-score, quando pedida, é aplicada "
    "sobre os valores do período de referência. Correlação não é calculada aqui."
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _source() -> SourceInfo:
    return SourceInfo(source="ribeira-data-hub", retrieved_at=_now())


def _validate_codes(codes: list[str]) -> list[str]:
    if len(codes) > 50:
        raise IntelligenceError(
            f"Muitos municípios: {len(codes)} (máximo 50 por requisição).",
            code="too_many_municipalities",
            status_code=422,
        )
    seen: list[str] = []
    for code in codes:
        validate_ibge_code(code)
        if code not in seen:
            seen.append(code)
    return seen


async def _fetch_series(
    client: DataHubClient, indicator: str, ibge_code: str
) -> list[tuple[str, float]]:
    """Série histórica (período, valor numérico) de um indicador/município."""
    payload = await client.get_indicator_history(indicator, territory=ibge_code, limit=1000)
    points: list[tuple[str, float]] = []
    for raw in extract_list(payload):
        parsed = parse_history_point(raw)
        period, value = parsed["period"], parsed["value"]
        if period is not None and isinstance(value, (int, float)):
            points.append((str(period), float(value)))
    points.sort(key=lambda item: item[0])
    return points


def _common_period(
    series_by_code: dict[str, list[tuple[str, float]]], reference_year: int | None
) -> str | None:
    if reference_year is not None:
        return str(reference_year)
    common: set[str] | None = None
    for points in series_by_code.values():
        periods = {p for p, _ in points}
        common = periods if common is None else common & periods
    if not common:
        return None
    return max(common)


def _percentiles(values: dict[str, float | None]) -> dict[str, float | None]:
    present = sorted(v for v in values.values() if v is not None)
    out: dict[str, float | None] = {}
    n = len(present)
    for code, value in values.items():
        if value is None or n < 2:
            out[code] = None
        else:
            below = sum(1 for v in present if v < value)
            out[code] = round(below / (n - 1) * 100.0, 2)
    return out


async def compare_indicator(
    client: DataHubClient,
    indicator: str,
    municipalities: list[str],
    reference_year: int | None = None,
    normalization: str = "none",
) -> BenchmarkIndicatorResult:
    codes = _validate_codes(municipalities)
    meta = get_indicator_meta(indicator)
    if indicator not in REAL_INDICATOR_CODES:
        unavailable = get_unavailable_meta(indicator)
        return BenchmarkIndicatorResult(
            indicator=indicator,
            status="unavailable",
            reason=(unavailable or {}).get("reason", "not_in_data_hub_catalog") if isinstance(unavailable, dict) else "not_in_data_hub_catalog",
            limitations=[
                f"Indicador '{indicator}' não existe no catálogo do Data Hub. "
                f"Fontes necessárias: {', '.join((unavailable or {}).get('required_sources', []) or ['a definir'])}."
                if unavailable
                else f"Indicador '{indicator}' não existe no catálogo do Data Hub."
            ],
        )
    if indicator not in NUMERIC_INDICATOR_CODES:
        return BenchmarkIndicatorResult(
            indicator=indicator,
            unit=meta["unit"] if meta else None,
            status="unavailable",
            reason="non_numeric_indicator",
            limitations=[f"Indicador '{indicator}' não é numérico (unidade: {meta['unit'] if meta else 'desconhecida'}) e não pode ser comparado."],
        )

    series_by_code = {code: await _fetch_series(client, indicator, code) for code in codes}
    period = _common_period(series_by_code, reference_year)
    limitations: list[str] = []
    if period is None:
        return BenchmarkIndicatorResult(
            indicator=indicator,
            unit=meta["unit"] if meta else None,
            status="incompatible_periods",
            reason="no_common_period",
            limitations=["Sem período comum entre os municípios para este indicador; sem ranking."],
        )
    values: dict[str, float | None] = {}
    for code, points in series_by_code.items():
        by_period = dict(points)
        values[code] = by_period.get(period)
        if values[code] is None:
            limitations.append(f"Município {code} sem valor em {period} para '{indicator}'.")
    present = [v for v in values.values() if v is not None]
    if not present:
        return BenchmarkIndicatorResult(
            indicator=indicator,
            unit=meta["unit"] if meta else None,
            reference_period=period,
            values=values,
            status="unavailable",
            reason="insufficient_source_data",
            limitations=[f"Nenhum município tem valor em {period} para '{indicator}'."],
        )

    ranking: list[str] | None = None
    if len(present) == len(codes):
        ranking = sorted(codes, key=lambda c: values[c] if values[c] is not None else float("-inf"), reverse=True)
    else:
        limitations.append("Ranking não calculado: nem todos os municípios têm valor no período de referência.")

    normalized: dict[str, float | None] | None = None
    if normalization in ("min_max", "z_score"):
        sorted_present = sorted(present)
        if normalization == "min_max":
            normed = normalize_minmax(sorted_present)
            if normed is None:
                limitations.append("Normalização min-max indisponível: todos os valores são iguais.")
            else:
                normalized = {
                    c: (round(normed[sorted_present.index(values[c])], 4) if values[c] is not None else None)
                    for c in codes
                }
        else:
            zs = zscores(sorted_present)
            if zs is None:
                limitations.append("Z-score indisponível: desvio-padrão zero.")
            else:
                normalized = {
                    c: (round(zs[sorted_present.index(values[c])], 4) if values[c] is not None else None)
                    for c in codes
                }

    mean = sum(present) / len(present)
    deviations = {
        c: (round((values[c] - mean) / mean * 100.0, 2) if values[c] is not None and mean != 0 else None)
        for c in codes
    }

    per_capita: dict[str, float | None] | None = None
    if indicator == "municipality_gdp":
        per_capita = {}
        for code in codes:
            pop_series = await _fetch_series(client, "population_estimate", code)
            pop = dict(pop_series).get(period)
            per_capita[code] = (values[code] / pop) if (values[code] is not None and pop) else None
        if all(v is None for v in per_capita.values()):
            limitations.append("Per capita indisponível: sem estimativa populacional no período.")
            per_capita = None

    return BenchmarkIndicatorResult(
        indicator=indicator,
        unit=meta["unit"] if meta else None,
        reference_period=period,
        values=values,
        normalized_values=normalized,
        ranking=ranking,
        percentiles=_percentiles(values),
        regional_mean=round(mean, 4),
        deviations_from_mean=deviations,
        per_capita_values=per_capita,
        status="available" if len(present) == len(codes) else "partial",
        limitations=limitations,
    )


async def compare(
    client: DataHubClient,
    municipalities: list[str],
    indicators: list[str],
    reference_year: int | None = None,
    normalization: str = "none",
) -> BenchmarkResponse:
    if normalization not in ("none", "min_max", "z_score"):
        raise IntelligenceError(
            f"Normalização inválida: {normalization!r}. Use none, min_max ou z_score.",
            code="invalid_normalization",
            status_code=422,
        )
    codes = _validate_codes(municipalities)
    # Indicadores em paralelo (Fase 8): cada um é 1 chamada de histórico ao Hub;
    # a ordem dos resultados é preservada pelo gather.
    results = list(
        await asyncio.gather(
            *(
                compare_indicator(client, indicator, codes, reference_year, normalization)
                for indicator in indicators
            )
        )
    )
    return BenchmarkResponse(
        municipalities=codes,
        indicators=results,
        reference_year=reference_year,
        normalization=normalization,
        methodology=METHODOLOGY_BENCHMARK,
        source=_source(),
    )


async def rankings(
    client: DataHubClient,
    indicator: str,
    municipalities: list[str],
    reference_year: int | None = None,
) -> RankingsResponse:
    result = await compare_indicator(client, indicator, municipalities, reference_year)
    entries: list[RankingEntry] = []
    if result.ranking:
        for rank, code in enumerate(result.ranking, start=1):
            entries.append(
                RankingEntry(
                    ibge_code=code,
                    rank=rank,
                    value=result.values.get(code),
                    percentile=result.percentiles.get(code),
                    deviation_from_mean=result.deviations_from_mean.get(code),
                )
            )
    return RankingsResponse(
        indicator=indicator,
        reference_period=result.reference_period,
        entries=entries,
        methodology=METHODOLOGY_BENCHMARK,
        status=result.status,
        reason=result.reason,
        source=_source(),
    )
