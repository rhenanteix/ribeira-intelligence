#!/usr/bin/env python3
"""Bench simples contra um servidor rodando (Fase 8).

Uso:
    python scripts/bench.py [--base-url http://localhost:8001] [--n 20]

Mede p50/p95 dos endpoints de leitura principais. Não usa dado real nem
autenticação (as leituras são públicas por padrão). Serve para comparar
antes/depois de uma mudança e para validar um deploy — os números dependem
do ambiente e do Data Hub no ar, então interprete como ordem de grandeza.
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time

import httpx

ENDPOINTS = [
    ("GET", "/health"),
    ("GET", "/api/v1/territorial/municipalities"),
    ("GET", "/api/v1/territorial/3542602/profile"),
    ("GET", "/api/v1/territorial/regions/vale-do-ribeira/overview"),
    ("GET", "/api/v1/scores/3542602"),
    ("GET", "/api/v1/geo/3542602/coverage"),
    ("GET", "/api/v1/insights"),
    ("GET", "/metrics"),
]


def _p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))] if ordered else 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8001")
    parser.add_argument("--n", type=int, default=20)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    print(f"bench contra {base} ({args.n} repetições por endpoint)\n")
    print(f"{'endpoint':60s} {'p50':>7s} {'p95':>7s} {'status':>6s}")
    falhas = 0
    with httpx.Client(base_url=base, timeout=60.0) as client:
        for method, path in ENDPOINTS:
            tempos: list[float] = []
            status = 0
            for _ in range(args.n):
                inicio = time.perf_counter()
                resp = client.request(method, path)
                tempos.append(time.perf_counter() - inicio)
                status = resp.status_code
            if status != 200:
                falhas += 1
            print(f"{method} {path:56s} {statistics.median(tempos):7.3f} {_p95(tempos):7.3f} {status:6d}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
