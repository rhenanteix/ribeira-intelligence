"""Exceções de domínio e handlers padronizados (envelope de erro único)."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class IntelligenceError(Exception):
    """Erro de domínio com código estável e status HTTP."""

    def __init__(self, message: str, code: str = "internal_error", status_code: int = 500):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class DataHubError(IntelligenceError):
    """Falha ao falar com o Data Hub (resposta inválida, erro HTTP não mapeado)."""

    def __init__(self, message: str, code: str = "data_hub_error"):
        super().__init__(message, code=code, status_code=502)


class DataHubUnavailable(DataHubError):
    """Data Hub indisponível (timeout, conexão recusada, circuit-breaker aberto)."""

    def __init__(self, message: str = "Ribeira Data Hub indisponível no momento"):
        super().__init__(message, code="data_hub_unavailable")


class DataHubNotFound(DataHubError):
    """Recurso inexistente no Data Hub (ex.: indicador ou município desconhecido)."""

    def __init__(self, message: str = "Recurso não encontrado no Data Hub"):
        super().__init__(message, code="data_hub_not_found")
        self.status_code = 404


class DataHubRateLimited(DataHubError):
    """Rate limit do Data Hub atingido (429) mesmo após retries."""

    def __init__(self, message: str = "Limite de requisições do Data Hub atingido"):
        super().__init__(message, code="data_hub_rate_limited")
        self.status_code = 502


class InvalidIbgeCode(IntelligenceError):
    """Código IBGE inválido — deve ter 7 dígitos numéricos."""

    def __init__(self, code: str):
        super().__init__(
            f"Código IBGE inválido: {code!r}. Esperado: 7 dígitos numéricos.",
            code="invalid_ibge_code",
            status_code=422,
        )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(IntelligenceError)
    async def _intelligence_error(request: Request, exc: IntelligenceError) -> JSONResponse:
        logger.warning("erro de domínio: %s (%s)", exc.message, exc.code)
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(Exception)
    async def _erro_inesperado(request: Request, exc: Exception) -> JSONResponse:
        # Nunca vazar detalhe interno nem segredo no corpo da resposta.
        logger.exception("erro inesperado")
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "Erro interno inesperado."}},
        )
