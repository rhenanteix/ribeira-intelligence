"""Coleta do pacote de evidências (Fase 4).

Reaproveita as análises das Fases 1–3 — não recalcula nada do zero:
- tendências econômicas (Fase 2, com as séries já analisadas);
- overview econômico com HHI e participação setorial (Fase 2);
- overview e oferta turística Cadastur (Fase 3);
- lacunas transversais (Fase 3);
- pontos das séries (para identificar períodos de anomalias).

O pacote é um dicionário simples: as regras em ``rules.py`` são puras e
testáveis sem rede nem banco.
"""

from __future__ import annotations

from ...clients.data_hub.client import DataHubClient
from ...domain.entities import validate_ibge_code
from ...modules.normalize import extract_list, parse_history_point
from ..economic import service as economic_service
from ..gaps import service as gaps_service
from ..tourism import service as tourism_service

# Indicadores cujas séries alimentam as regras de tendência/crescimento.
TREND_INDICATORS = ["population_estimate", "municipality_gdp", "municipality_gdp_per_capita"]


async def collect_evidence(client: DataHubClient, ibge_code: str) -> dict:
    """Monta o pacote de evidências de um município a partir do Data Hub."""
    validate_ibge_code(ibge_code)
    trends = await economic_service.get_trends(client, ibge_code)
    overview = await economic_service.get_overview(client, ibge_code)
    tourism_overview = await tourism_service.get_overview(client, ibge_code)
    tourism_supply = await tourism_service.get_supply(client, ibge_code)
    gaps = await gaps_service.get_gaps(client, ibge_code)

    # Pontos das séries (período, valor) — para evidências de primeiro/último
    # valor e para identificar os períodos dos outliers.
    series_points: dict[str, list[tuple[str | None, float | int | None]]] = {}
    for code in TREND_INDICATORS:
        payload = await client.get_indicator_history(code, territory=ibge_code, limit=1000)
        series_points[code] = [
            (parse_history_point(raw)["period"], parse_history_point(raw)["value"])
            for raw in extract_list(payload)
        ]

    return {
        "ibge_code": ibge_code,
        "trend_analyses": [a.model_dump() for a in trends.analyses],
        "economic_overview": overview,
        "tourism_overview": tourism_overview,
        "tourism_supply": tourism_supply,
        "gaps": gaps,
        "series_points": series_points,
    }
