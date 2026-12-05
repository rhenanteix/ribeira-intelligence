"""Métricas em memória expostas em formato Prometheus (Fase 8).

Implementação leve, sem dependência nova: contadores e histogramas em
memória, renderizados como texto no formato Prometheus em ``GET /metrics``.

Coletado:
- ``ribeira_http_requests_total{method,route,status}`` — por rota (template).
- ``ribeira_http_request_duration_seconds{method,route}`` — histograma.
- ``ribeira_data_hub_calls_total{operation,outcome}`` — outcome ok|error.
- ``ribeira_data_hub_last_latency_ms{operation}`` — última latência por operação.
- ``ribeira_write_operations_total{operation}`` — generate/refresh/calculate.

Rotas com identificadores (IBGE, UUID) são normalizadas para o template da
rota, para não explodir a cardinalidade. ``/metrics`` e ``/health`` não são
contados (evita auto-inflação).
"""

from __future__ import annotations

import re
import threading
import time

_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0)
_ID_SEGMENT = re.compile(r"/(\d{7}|[0-9a-f]{8}-[0-9a-f-]{27,})")


def normalize_route(path: str) -> str:
    """Normaliza segmentos identificadores para o template da rota."""
    return _ID_SEGMENT.sub(r"/{id}", path)


class MetricsRegistry:
    """Registro em memória (thread-safe para o uso via middleware/cliente)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._request_counts: dict[tuple[str, str, str], int] = {}
        self._latency_buckets: dict[tuple[str, str], list[int]] = {}
        self._latency_sums: dict[tuple[str, str], float] = {}
        self._latency_counts: dict[tuple[str, str], int] = {}
        self._hub_calls: dict[tuple[str, str], int] = {}
        self._hub_last_latency: dict[str, float] = {}
        self._write_ops: dict[str, int] = {}
        self.started_at = time.time()

    def reset(self) -> None:
        with self._lock:
            self.__init__()

    # -- HTTP ------------------------------------------------------------------
    def record_request(self, method: str, route: str, status_code: int, duration_s: float) -> None:
        route = normalize_route(route)
        key = (method, route, str(status_code))
        bucket_key = (method, route)
        with self._lock:
            self._request_counts[key] = self._request_counts.get(key, 0) + 1
            buckets = self._latency_buckets.setdefault(bucket_key, [0] * (len(_BUCKETS) + 1))
            for i, edge in enumerate(_BUCKETS):
                if duration_s <= edge:
                    buckets[i] += 1
            buckets[-1] += 1  # +Inf
            self._latency_sums[bucket_key] = self._latency_sums.get(bucket_key, 0.0) + duration_s
            self._latency_counts[bucket_key] = self._latency_counts.get(bucket_key, 0) + 1

    # -- Data Hub ---------------------------------------------------------------
    def record_data_hub_call(self, operation: str, outcome: str, latency_ms: float) -> None:
        with self._lock:
            key = (operation, outcome)
            self._hub_calls[key] = self._hub_calls.get(key, 0) + 1
            self._hub_last_latency[operation] = latency_ms

    def data_hub_stats(self) -> dict[str, object]:
        """Totais do Hub para /system/integrations/status."""
        with self._lock:
            total = sum(self._hub_calls.values())
            errors = sum(v for (op, outcome), v in self._hub_calls.items() if outcome != "ok")
            last = dict(self._hub_last_latency)
        return {
            "total_calls": total,
            "error_count": errors,
            "recent_error_rate": (errors / total) if total else None,
            "last_latency_ms": last,
        }

    # -- operações de escrita ----------------------------------------------------
    def record_write_operation(self, operation: str) -> None:
        with self._lock:
            self._write_ops[operation] = self._write_ops.get(operation, 0) + 1

    # -- renderização --------------------------------------------------------------
    def render_prometheus(self) -> str:
        lines: list[str] = []
        with self._lock:
            lines.append("# HELP ribeira_http_requests_total Requisições HTTP por rota e status.")
            lines.append("# TYPE ribeira_http_requests_total counter")
            for (method, route, status), count in sorted(self._request_counts.items()):
                lines.append(
                    f'ribeira_http_requests_total{{method="{method}",route="{route}",status="{status}"}} {count}'
                )
            lines.append("# HELP ribeira_http_request_duration_seconds Latência HTTP por rota.")
            lines.append("# TYPE ribeira_http_request_duration_seconds histogram")
            for (method, route), buckets in sorted(self._latency_buckets.items()):
                for i, edge in enumerate(_BUCKETS):
                    lines.append(
                        f'ribeira_http_request_duration_seconds_bucket{{method="{method}",route="{route}",le="{edge}"}} {buckets[i]}'
                    )
                lines.append(
                    f'ribeira_http_request_duration_seconds_bucket{{method="{method}",route="{route}",le="+Inf"}} {buckets[-1]}'
                )
                total = self._latency_counts.get((method, route), 0)
                lines.append(
                    f'ribeira_http_request_duration_seconds_sum{{method="{method}",route="{route}"}} {self._latency_sums.get((method, route), 0.0):.6f}'
                )
                lines.append(
                    f'ribeira_http_request_duration_seconds_count{{method="{method}",route="{route}"}} {total}'
                )
            lines.append("# HELP ribeira_data_hub_calls_total Chamadas ao Data Hub por operação e resultado.")
            lines.append("# TYPE ribeira_data_hub_calls_total counter")
            for (operation, outcome), count in sorted(self._hub_calls.items()):
                lines.append(
                    f'ribeira_data_hub_calls_total{{operation="{operation}",outcome="{outcome}"}} {count}'
                )
            lines.append("# HELP ribeira_write_operations_total Operações de escrita por tipo.")
            lines.append("# TYPE ribeira_write_operations_total counter")
            for operation, count in sorted(self._write_ops.items()):
                lines.append(f'ribeira_write_operations_total{{operation="{operation}"}} {count}')
        lines.append("")
        return "\n".join(lines)


# Singleton usado pelo middleware e pelo cliente do Data Hub.
METRICS = MetricsRegistry()
