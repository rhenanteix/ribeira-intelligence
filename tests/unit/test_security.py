"""Testes unitários de segurança (Fase 8): chaves por escopo, redação de
segredos em logs e evento de auditoria. Nenhum valor de chave real é usado
aqui — os valores são fictícios e servem só para provar a comparação."""

import json
import logging
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import ribeira_intelligence.core.security as security
from ribeira_intelligence.core.audit import audit_event
from ribeira_intelligence.core.logging import JsonFormatter, redact_secrets


def _settings(**overrides):
    base = {"api_key": "", "api_read_key": "", "api_write_key": "", "rate_limit_per_minute": 300}
    base.update(overrides)
    return SimpleNamespace(**base)


# -- escopos -----------------------------------------------------------------
def test_sem_chave_configurada_modo_aberto(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: _settings())
    assert security.resolve_scope("qualquer-coisa", _settings()) == "open"
    assert security.require_write_key(None) == "open"
    assert security.require_write_key("qualquer-coisa") == "open"


def test_escopos_resolvidos_por_chave():
    settings = _settings(api_key="legada-1", api_read_key="leitura-1", api_write_key="escrita-1")
    assert security.resolve_scope("legada-1", settings) == "legacy"
    assert security.resolve_scope("leitura-1", settings) == "read"
    assert security.resolve_scope("escrita-1", settings) == "write"
    assert security.resolve_scope("errada", settings) is None
    assert security.resolve_scope(None, settings) is None


def test_chave_de_leitura_nao_escreve(monkeypatch):
    monkeypatch.setattr(
        security, "get_settings", lambda: _settings(api_read_key="leitura-1", api_write_key="escrita-1")
    )
    with pytest.raises(HTTPException) as exc:
        security.require_write_key("leitura-1")
    assert exc.value.status_code == 401
    assert security.require_write_key("escrita-1") == "write"
    with pytest.raises(HTTPException):
        security.require_write_key(None)


def test_chave_legada_continua_com_acesso_total(monkeypatch):
    monkeypatch.setattr(
        security, "get_settings", lambda: _settings(api_key="legada-1", api_read_key="leitura-1")
    )
    assert security.require_write_key("legada-1") == "legacy"
    assert security.require_read_key("legada-1") == "legacy"


def test_require_read_key_so_exige_quando_configurada(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: _settings())
    assert security.require_read_key(None) == "open"  # leituras públicas por padrão
    monkeypatch.setattr(security, "get_settings", lambda: _settings(api_read_key="leitura-1"))
    assert security.require_read_key("leitura-1") == "read"
    with pytest.raises(HTTPException) as exc:
        security.require_read_key("escrita-qualquer")
    assert exc.value.status_code == 401


def test_alias_require_api_key_e_escrita(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: _settings(api_write_key="escrita-1"))
    assert security.require_api_key("escrita-1") == "write"


# -- redação de segredos -------------------------------------------------------
@pytest.mark.parametrize(
    "texto",
    [
        "falha ao chamar o Hub com api_key=segredo-abc123",
        "Authorization: Bearer token-secreto-xyz",
        "token=abc123 e api-key: 'outro-segredo'",
    ],
)
def test_redact_secrets_remove_valores(texto):
    saida = redact_secrets(texto)
    assert "segredo" not in saida
    assert "token-secreto" not in saida
    assert "[REDACTED]" in saida


def test_redact_secrets_preserva_texto_normal():
    assert redact_secrets("município 3542602 sem dados") == "município 3542602 sem dados"


def test_formatter_nao_vaza_chave_em_campo_extra(caplog):
    logger = logging.getLogger("teste-seguranca-format")
    logger.setLevel(logging.INFO)
    with caplog.at_level(logging.INFO, logger="teste-seguranca-format"):
        logger.info("tentativa com chave", extra={"api_key": "segredo-abc123"})
    assert caplog.records
    formatted = JsonFormatter().format(caplog.records[-1])
    assert "segredo-abc123" not in formatted
    assert "[REDACTED]" in formatted
    payload = json.loads(formatted)
    assert payload["api_key"] == "[REDACTED]"


# -- auditoria -----------------------------------------------------------------
def test_audit_event_registra_escopo_e_nao_a_chave(caplog):
    with caplog.at_level(logging.INFO, logger="ribeira_intelligence.audit"):
        audit_event(
            "POST /api/v1/insights/generate",
            scope="write",
            request_id="req-teste",
            status_code=200,
            detail="2 municípios",
        )
    assert caplog.records
    record = caplog.records[-1]
    assert record.audit_action == "POST /api/v1/insights/generate"
    assert record.actor_scope == "write"
    assert record.status_code == 200


# -- validação de entradas (Fase 8) --------------------------------------------
def test_status_de_ciclo_de_vida_invalido_da_422():
    from ribeira_intelligence.core.exceptions import IntelligenceError
    from ribeira_intelligence.domain.entities import validate_lifecycle_status

    assert validate_lifecycle_status("active") == "active"
    assert validate_lifecycle_status("expired") == "expired"
    with pytest.raises(IntelligenceError) as exc:
        validate_lifecycle_status("qualquer-coisa")
    assert exc.value.status_code == 422


def test_benchmark_request_limita_tamanho():
    from pydantic import ValidationError

    from ribeira_intelligence.schemas import (
        BenchmarkRequest,
        GenerateRequest,
        ReportGenerateRequest,
    )

    with pytest.raises(ValidationError):
        BenchmarkRequest(municipalities=[f"354260{i}" for i in range(51)], indicators=["municipality_gdp"])
    with pytest.raises(ValidationError):
        GenerateRequest(municipalities=[f"354260{i}" for i in range(51)])
    with pytest.raises(ValidationError):
        ReportGenerateRequest(template_id="diagnostico-municipal", municipalities=[f"354260{i}" for i in range(51)])
    ok = BenchmarkRequest(municipalities=["3542602"], indicators=["municipality_gdp"])
    assert ok.municipalities == ["3542602"]
