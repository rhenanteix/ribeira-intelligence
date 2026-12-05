"""Testes de desempenho (Fase 8): latência dos endpoints principais com o Hub
mockado (cliente falso) e banco SQLite em memória.

Não são números de produção — medem regressão local e documentam a ordem de
grandeza. Limiares generosos (ambiente de CI é mais lento que o laptop);
o que importa é detectar um endpoint que passe de segundos para dezenas de
segundos (ex.: o bug da Fase 6, fetches sequenciais da região).

Rode com ``pytest tests/performance -s`` para ver a tabela.
"""

import statistics
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from ribeira_intelligence.core.dependencies import get_data_hub_client
from ribeira_intelligence.infrastructure.database.models import Base
from ribeira_intelligence.main import create_app
from tests.conftest import TourismFakeDataHubClient

# (método, caminho, corpo, p95 máximo aceito em segundos)
CASES = [
    ("GET", "/health", None, 0.5),
    ("GET", "/api/v1/territorial/3542602/profile", None, 2.0),
    ("GET", "/api/v1/territorial/3542602/history?indicator=municipality_gdp", None, 2.0),
    ("GET", "/api/v1/territorial/regions/vale-do-ribeira/overview", None, 5.0),
    (
        "POST",
        "/api/v1/benchmark/compare",
        {"municipalities": ["3542602", "3514809"], "indicators": ["municipality_gdp", "population_estimate"]},
        3.0,
    ),
    ("GET", "/api/v1/scores/3542602", None, 5.0),
    ("GET", "/api/v1/geo/3542602/coverage", None, 5.0),
    ("GET", "/api/v1/insights", None, 2.0),
]

N = 5  # repetições por endpoint (TestClient é lento; 5 bastam para p95 local)


@pytest.fixture
async def perf_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    app = create_app()
    app.dependency_overrides[get_data_hub_client] = lambda: TourismFakeDataHubClient()
    app.state.db_engine = engine
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(0.95 * len(ordered)))
    return ordered[index]


def test_latencia_dos_endpoints_principais(perf_client):
    resultados: list[tuple[str, float, float, float]] = []
    for method, path, body, limite_p95 in CASES:
        tempos: list[float] = []
        for _ in range(N):
            inicio = time.perf_counter()
            if method == "GET":
                resp = perf_client.get(path)
            else:
                resp = perf_client.post(path, json=body)
            tempos.append(time.perf_counter() - inicio)
            assert resp.status_code == 200, f"{method} {path} -> {resp.status_code}: {resp.text[:200]}"
        p50 = statistics.median(tempos)
        p95 = _p95(tempos)
        resultados.append((f"{method} {path}", p50, p95, limite_p95))
        assert p95 < limite_p95, f"{method} {path}: p95 {p95:.2f}s acima do limite {limite_p95}s"
    print("\n--- desempenho (Hub mockado, SQLite em memória) ---")
    print(f"{'endpoint':70s} {'p50':>7s} {'p95':>7s} {'limite':>7s}")
    for nome, p50, p95, limite in resultados:
        print(f"{nome:70s} {p50:7.3f} {p95:7.3f} {limite:7.1f}")
