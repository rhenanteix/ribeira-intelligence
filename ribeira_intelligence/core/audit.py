"""Log de auditoria das operações de escrita (Fase 8).

Registra quem/quando/o quê para generate/refresh/calculate — com o escopo
da chave (``open``/``read``/``write``/``legacy``), nunca o valor da chave,
nenhum token e nenhum dado pessoal. O Intelligence não trata dado pessoal
(ver ``docs/SECURITY.md``), então o registro é só operacional.
"""

from __future__ import annotations

import logging

audit_logger = logging.getLogger("ribeira_intelligence.audit")


def audit_event(
    action: str,
    *,
    scope: str,
    request_id: str = "-",
    status_code: int | None = None,
    detail: str | None = None,
    **fields: object,
) -> None:
    """Emite um evento de auditoria como log estruturado (JSON, via formatter)."""
    extra: dict[str, object] = {
        "audit_action": action,
        "actor_scope": scope,
        "request_id": request_id,
    }
    if status_code is not None:
        extra["status_code"] = status_code
    if detail:
        extra["detail"] = detail
    extra.update(fields)
    audit_logger.info("auditoria: %s", action, extra=extra)
