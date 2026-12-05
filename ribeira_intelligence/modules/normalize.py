"""Normalização tolerante das respostas do Data Hub.

O Hub pode devolver listas nuas ou envelopes ({"items": [...]}, {"data": ...}).
Estes helpers extraem listas/dicionários sem inventar campos: tudo que não for
reconhecido vai para ``attributes`` e é devolvido como veio.
"""

from __future__ import annotations

from typing import Any


def extract_list(payload: Any) -> list[dict[str, Any]]:
    """Extrai uma lista de objetos de uma resposta do Hub (lista ou envelope)."""
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("items", "municipalities", "indicators", "observations", "history", "data", "results"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        # Um único objeto também conta como lista de 1.
        return [payload]
    return []


def extract_dict(payload: Any) -> dict[str, Any]:
    """Extrai um objeto de uma resposta do Hub (dicionário ou envelope)."""
    if isinstance(payload, dict):
        for key in ("data", "municipality", "item"):
            value = payload.get(key)
            if isinstance(value, dict):
                return value
        return payload
    return {}


def _first(d: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in d and d[key] is not None:
            return d[key]
    return None


def parse_municipality(raw: dict[str, Any]) -> dict[str, Any]:
    code = _first(raw, "ibge_code", "code", "codigo_ibge", "ibge", "id")
    return {
        "ibge_code": str(code) if code is not None else "",
        "name": _first(raw, "name", "nome", "municipality"),
        "uf": _first(raw, "uf", "state", "estado"),
        "attributes": {k: v for k, v in raw.items()},
    }


def parse_indicator(raw: dict[str, Any], municipality_code: str) -> dict[str, Any]:
    """Normaliza um indicador; valor ausente vira status unavailable, nunca 0."""
    code = _first(raw, "indicator", "code", "indicator_code", "codigo", "id")
    value = _first(raw, "value", "valor")
    status = _first(raw, "status")
    if value is None:
        status = "unavailable"
    elif status not in ("available", "unavailable", "stale", "partial"):
        status = "available"
    return {
        "indicator": str(code) if code is not None else "unknown",
        "municipality_code": municipality_code,
        "value": value,
        "unit": _first(raw, "unit", "unidade"),
        "reference_period": _first(raw, "reference_period", "period", "periodo", "reference"),
        "updated_at": _to_str(_first(raw, "updated_at", "updated", "data_atualizacao")),
        "source": _first(raw, "source", "fonte"),
        "status": status,
        "reason": _first(raw, "reason", "motivo") or (
            "insufficient_source_data" if value is None else None
        ),
        "required_sources": _first(raw, "required_sources"),
    }


def _to_str(value: Any) -> str | None:
    return str(value) if value is not None else None


def parse_history_point(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "period": _to_str(_first(raw, "period", "periodo", "reference_period", "date", "year")),
        "value": _first(raw, "value", "valor"),
    }
