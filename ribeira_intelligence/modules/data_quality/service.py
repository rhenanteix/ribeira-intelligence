"""Serviço de qualidade de dados — disponibilidade e cobertura por indicador.

Não julga a qualidade intrínseca do dado (isso é papel do Hub); verifica o que
o Intelligence consegue consumir: catálogo de indicadores x o que existe para
o município, com status available / unavailable / stale / partial.
"""

from __future__ import annotations

from datetime import datetime, timezone

from ...clients.data_hub.client import DataHubClient
from ...domain.entities import validate_ibge_code
from ...schemas import AvailabilityItem, DataAvailabilityResponse, IndicatorValue, SourceInfo
from ..normalize import extract_list, parse_indicator


def _is_stale(reference_period: str | None, updated_at: str | None) -> bool:
    """Stale heurístico e documentado: período de referência com ano <= ano atual - 5.

    O limiar é 5 anos (não 3) porque indicadores oficiais legítimos têm defasagem
    de 2-3 anos (ex.: PIB municipal). Só é aplicado quando há período/ano
    explícito; sem essa informação, o indicador não é marcado como stale.
    """
    if not reference_period:
        return False
    year = reference_period.strip()[:4]
    if not year.isdigit():
        return False
    return datetime.now(timezone.utc).year - int(year) >= 5


async def check_availability(client: DataHubClient, ibge_code: str) -> DataAvailabilityResponse:
    validate_ibge_code(ibge_code)
    catalog = extract_list(await client.list_indicators())
    catalog_codes = []
    for raw in catalog:
        code = raw.get("code") or raw.get("indicator") or raw.get("indicator_code")
        if code:
            catalog_codes.append(str(code))

    municipality_indicators = extract_list(
        await client.get_municipality_indicators(ibge_code)
    )
    by_code: dict[str, IndicatorValue] = {}
    for raw in municipality_indicators:
        parsed = IndicatorValue(**parse_indicator(raw, ibge_code))
        by_code[parsed.indicator] = parsed

    items: list[AvailabilityItem] = []
    # Indicadores presentes no município.
    for code, parsed in by_code.items():
        status = parsed.status
        if status == "available" and _is_stale(parsed.reference_period, parsed.updated_at):
            status = "stale"
        items.append(
            AvailabilityItem(
                indicator=code,
                status=status,
                reason=parsed.reason,
                reference_period=parsed.reference_period,
            )
        )
    # Indicadores do catálogo ausentes no município.
    for code in catalog_codes:
        if code not in by_code:
            items.append(
                AvailabilityItem(
                    indicator=code,
                    status="unavailable",
                    reason="not_present_for_municipality",
                )
            )

    available = sum(1 for item in items if item.status == "available")
    unavailable = sum(1 for item in items if item.status == "unavailable")
    total = len(items)
    return DataAvailabilityResponse(
        municipality_code=ibge_code,
        total_indicators=total,
        available=available,
        unavailable=unavailable,
        coverage=(available / total) if total else None,
        items=items,
        checked_at=datetime.now(timezone.utc),
        source=SourceInfo(source="ribeira-data-hub", retrieved_at=datetime.now(timezone.utc)),
    )
