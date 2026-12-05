"""Testes unitários de métricas (Fase 8): contadores, histograma, renderização
Prometheus e normalização de rotas. Sem dependência externa."""

import pytest

from ribeira_intelligence.core.metrics import MetricsRegistry, normalize_route


def test_normalize_route_troca_identificadores():
    assert normalize_route("/api/v1/territorial/3542602/profile") == "/api/v1/territorial/{id}/profile"
    assert normalize_route("/api/v1/insights/123e4567-e89b-12d3-a456-426614174000") == "/api/v1/insights/{id}"
    assert normalize_route("/api/v1/territorial/municipalities") == "/api/v1/territorial/municipalities"


def test_contador_e_histograma():
    m = MetricsRegistry()
    m.record_request("GET", "/api/v1/territorial/{id}/profile", 200, 0.04)
    m.record_request("GET", "/api/v1/territorial/{id}/profile", 200, 0.6)
    m.record_request("GET", "/api/v1/territorial/{id}/profile", 502, 0.01)
    out = m.render_prometheus()
    assert 'ribeira_http_requests_total{method="GET",route="/api/v1/territorial/{id}/profile",status="200"} 2' in out
    assert 'ribeira_http_requests_total{method="GET",route="/api/v1/territorial/{id}/profile",status="502"} 1' in out
    assert 'ribeira_http_request_duration_seconds_count{method="GET",route="/api/v1/territorial/{id}/profile"} 3' in out
    # Buckets cumulativos: le=0.05 deve contar 2 (0.04 e 0.01); le=1.0 conta 3.
    assert 'le="0.05"} 2' in out
    assert 'le="+Inf"} 3' in out


def test_data_hub_stats_e_erro_recente():
    m = MetricsRegistry()
    assert m.data_hub_stats()["recent_error_rate"] is None  # sem chamadas
    m.record_data_hub_call("api/v1/indicators", "ok", 12.0)
    m.record_data_hub_call("api/v1/indicators", "ok", 10.0)
    m.record_data_hub_call("api/v1/indicators", "error", 30000.0)
    stats = m.data_hub_stats()
    assert stats["total_calls"] == 3
    assert stats["error_count"] == 1
    assert stats["recent_error_rate"] == pytest.approx(1 / 3)
    assert stats["last_latency_ms"] == {"api/v1/indicators": 30000.0}


def test_write_operations():
    m = MetricsRegistry()
    m.record_write_operation("generate")
    m.record_write_operation("generate")
    assert 'ribeira_write_operations_total{operation="generate"} 2' in m.render_prometheus()


def test_reset_limpa_tudo():
    m = MetricsRegistry()
    m.record_request("GET", "/x", 200, 0.01)
    m.reset()
    assert m.render_prometheus().count("ribeira_http_requests_total{") == 0
