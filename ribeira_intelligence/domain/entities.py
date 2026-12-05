"""Entidades de domínio do Intelligence.

Regra dura: nenhuma entidade carrega valor inventado. Um indicador ausente é
``value=None`` com ``status="unavailable"`` e um motivo — nunca 0.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from ..core.exceptions import IntelligenceError, InvalidIbgeCode

_IBGE_RE = re.compile(r"^\d{7}$")

# Status de ciclo de vida de insights/oportunidades (Fase 4).
LIFECYCLE_STATUSES = ("active", "superseded", "expired")


def validate_ibge_code(code: str) -> str:
    """Valida um código IBGE: exatamente 7 dígitos numéricos."""
    if not _IBGE_RE.match(code or ""):
        raise InvalidIbgeCode(code)
    return code


def validate_lifecycle_status(status: str) -> str:
    """Valida o status de ciclo de vida (Fase 8): sem ele, um valor inválido
    só devolveria lista vazia — silenciosamente errado."""
    if status not in LIFECYCLE_STATUSES:
        raise IntelligenceError(
            f"Status inválido: {status!r}. Use active, superseded ou expired.",
            code="invalid_status",
            status_code=422,
        )
    return status


@dataclass
class Municipality:
    """Município, com os campos que o Data Hub efetivamente devolver."""

    ibge_code: str
    name: str | None = None
    uf: str | None = None
    attributes: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        validate_ibge_code(self.ibge_code)


@dataclass
class Indicator:
    """Um indicador territorial, com metadados de origem e cobertura."""

    code: str
    municipality_code: str
    value: float | int | str | None = None
    unit: str | None = None
    reference_period: str | None = None
    updated_at: datetime | str | None = None
    source: str | None = None
    dataset: str | None = None
    methodology: str | None = None
    status: str = "available"  # available | unavailable | stale | partial
    reason: str | None = None

    def __post_init__(self) -> None:
        validate_ibge_code(self.municipality_code)
        if self.value is None and self.status == "available":
            self.status = "unavailable"
            self.reason = self.reason or "insufficient_source_data"


@dataclass
class IndicatorObservation:
    """Uma observação (ponto) de série histórica de um indicador."""

    indicator_code: str
    municipality_code: str
    period: str | None = None
    value: float | int | None = None
    source: str | None = None
