"""Logging estruturado em JSON + request-id (contextvar, propagado nos logs).

Redação de segredos (Fase 8): antes de formatar, qualquer valor que pareça
uma chave/token/senha é substituído por ``[REDACTED]`` — em mensagens e em
campos extras. Nunca registre ``API_KEY``, ``DATA_HUB_API_KEY`` ou o header
``Authorization`` em chamadas de log.
"""

import contextvars
import json
import logging
import re
import uuid
from datetime import datetime, timezone

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

# Padrões de segredo em texto livre (mensagens de log): chave=valor e Bearer.
_SECRET_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|api[_-]?token|access[_-]?token|password|passwd|secret)\s*[:=]\s*['\"]?\S+"),
    re.compile(r"(?i)(authorization\s*:\s*bearer\s+)\S+"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"),
)
_SECRET_FIELD_NAMES = {"api_key", "api-key", "x-api-key", "data_hub_api_key", "token", "password", "secret", "authorization"}


def redact_secrets(text: str) -> str:
    """Substitui valores de segredos em texto livre por ``[REDACTED]``."""
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(lambda m: f"{m.group(1)}[REDACTED]", text)
    return text


def _redact_value(key: str, value: object) -> object:
    if key.lower() in _SECRET_FIELD_NAMES:
        return "[REDACTED]"
    if isinstance(value, str):
        return redact_secrets(value)
    return value


class JsonFormatter(logging.Formatter):
    """Formata cada registro como uma linha JSON (nível, mensagem, request_id...)."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
            "request_id": request_id_var.get(),
        }
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        # Campos extras passados via logger.info(..., extra={...})
        for key, value in record.__dict__.items():
            if key not in {
                "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
                "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
                "created", "msecs", "relativeCreated", "thread", "threadName",
                "processName", "process", "message", "asctime",
            }:
                try:
                    json.dumps(value)
                    payload[key] = _redact_value(key, value)
                except TypeError:
                    payload[key] = str(value)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    # Silencia logs barulhentos de libs sem desligar erros.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def new_request_id() -> str:
    return str(uuid.uuid4())
