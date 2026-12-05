"""Segurança da Fase 8: chaves de API por escopo + rate limit em memória.

Modelo de chaves (ver ``docs/SECURITY.md``):

- ``API_KEY`` (legada): acesso total — leitura e escrita. Mantida por
  compatibilidade com as Fases 1–7.
- ``API_WRITE_KEY``: só escrita (generate/refresh/calculate).
- ``API_READ_KEY``: só leitura (quando configurada, leituras passam a exigir
  chave — opt-in; por padrão as leituras são públicas, porque os dados
  territoriais agregados não contêm dado pessoal).

Sem nenhuma chave configurada, o modo é aberto (desenvolvimento local) — o
comportamento das Fases 1–7 é preservado. Em produção, configure ao menos
``API_WRITE_KEY`` (ou ``API_KEY``).

A comparação de chaves usa ``hmac.compare_digest`` (tempo constante).
Nenhuma chave é registrada em log — ver ``core/logging.py`` (redação) e
``core/audit.py`` (o escopo é registrado, nunca o valor da chave).

Rate limit: janela deslizante simples por IP, em memória (suficiente para
a Fase 8; Redis poderá substituir depois, sem mudar a interface).
"""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque

from fastapi import Header, HTTPException, Request

from .config import get_settings

# Escopos aceitos por tipo de operação.
_WRITE_SCOPES = ("write", "legacy")
_READ_SCOPES = ("read", "write", "legacy")


def _configured_keys(settings) -> dict[str, str]:
    """Chaves configuradas, por escopo. ``getattr`` defensivo: testes antigos
    substituem ``get_settings`` por um namespace sem os campos novos."""
    keys: dict[str, str] = {}
    legacy = getattr(settings, "api_key", "") or ""
    write = getattr(settings, "api_write_key", "") or ""
    read = getattr(settings, "api_read_key", "") or ""
    if legacy:
        keys["legacy"] = legacy
    if write:
        keys["write"] = write
    if read:
        keys["read"] = read
    return keys


def resolve_scope(provided_key: str | None, settings=None) -> str | None:
    """Escopo da chave apresentada, ou ``None`` quando ausente/inválida.

    Devolve ``"open"`` quando nenhuma chave está configurada (modo dev).
    """
    settings = settings if settings is not None else get_settings()
    keys = _configured_keys(settings)
    if not keys:
        return "open"
    if not provided_key:
        return None
    for scope, value in keys.items():
        if hmac.compare_digest(provided_key, value):
            return scope
    return None


def _require_scope(
    allowed_scopes: tuple[str, ...],
    x_api_key: str | None,
    operation: str,
) -> str:
    settings = get_settings()
    keys = _configured_keys(settings)
    if not keys:
        return "open"
    scope = resolve_scope(x_api_key, settings)
    if scope is None or scope not in allowed_scopes:
        raise HTTPException(status_code=401, detail="API key ausente ou sem escopo para esta operação.")
    return scope


def require_write_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> str:
    """Exige chave com escopo de escrita (``API_KEY`` legada ou ``API_WRITE_KEY``).

    Usada por todos os endpoints de escrita: generate/refresh/calculate.
    Devolve o escopo resolvido (útil para auditoria).
    """
    return _require_scope(_WRITE_SCOPES, x_api_key, "write")


def require_read_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> str:
    """Exige chave de leitura (opt-in: só tem efeito quando ``API_READ_KEY``
    está configurada; sem ela, permite — as leituras são públicas por padrão).
    """
    settings = get_settings()
    if not getattr(settings, "api_read_key", ""):
        return "open"
    return _require_scope(_READ_SCOPES, x_api_key, "read")


def require_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> str:
    """Alias de compatibilidade (Fases 1–7): equivale a ``require_write_key``."""
    return require_write_key(x_api_key)


class RateLimiter:
    """Rate limit em memória: N requisições por minuto por IP."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, client_ip: str) -> bool:
        if self.per_minute <= 0:
            return True
        now = time.monotonic()
        window = self._hits[client_ip]
        while window and window[0] <= now - 60:
            window.popleft()
        if len(window) >= self.per_minute:
            return False
        window.append(now)
        return True


def rate_limit_dependency(request: Request) -> None:
    limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        return
    client_ip = request.client.host if request.client else "unknown"
    if not limiter.check(client_ip):
        raise HTTPException(status_code=429, detail="Muitas requisições. Tente novamente em instantes.")
