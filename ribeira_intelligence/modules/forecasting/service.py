"""Serviço de projeções (Fase 7).

- Busca a série histórica no Data Hub (``get_indicator_history``);
- limpa os pontos (sem imputação) e projeta via ``forecast_series``;
- persiste o resultado em ``forecasts`` (histórico de projeções, com método,
  backtest e limitações — nunca sobrescreve projeções antigas).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from ...clients.data_hub.client import DataHubClient
from ...domain.entities import validate_ibge_code
from ...domain.indicators import FORECASTABLE_INDICATORS
from ...domain.indicators import get_indicator_meta as get_indicator_info
from ...infrastructure.database.models import Forecast
from ...infrastructure.database.session import get_session_factory
from ...schemas import ForecastResponse
from .models import MODEL_VERSION, clean_points, forecast_series

METHODOLOGY_FORECAST = (
    "Forecast Engine v1 (2026-12-05-v1): métodos naive, moving_average, linear e "
    "exponential_smoothing (Python puro); ARIMA só por elegibilidade (mín. 20 obs.). "
    "Seleção automática por menor RMSE em backtest temporal; intervalo aproximado "
    "de 95% a partir dos resíduos. Séries anuais curtas (3 obs.) só elegem naive e "
    "suavização exponencial. Ver docs/FORECAST_METHODOLOGY.md."
)

DEFAULT_MUNICIPALITIES = ["3542602", "3514809"]  # Registro/SP e Eldorado/SP


def _now() -> datetime:
    return datetime.now(timezone.utc)


def forecast_to_response(row: Forecast) -> ForecastResponse:
    return ForecastResponse(
        id=str(row.id),
        municipality_code=row.ibge_code,
        indicator_id=row.indicator_id,
        method=row.method,
        model_version=row.model_version,
        horizon=row.horizon,
        status=row.status,
        observed=list(row.observed or []),
        predicted=list(row.predicted or []),
        backtest=dict(row.backtest) if row.backtest else None,
        ineligibility_reason=row.ineligibility_reason,
        methodology=row.methodology or METHODOLOGY_FORECAST,
        limitations=list(row.limitations or []),
        generated_at=row.created_at,
    )


async def generate_forecast_for_municipality(
    session, client: DataHubClient, ibge_code: str, indicator_id: str, horizon: int, method: str | None
) -> Forecast:
    """Gera (e persiste) uma projeção para um município+indicador."""
    validate_ibge_code(ibge_code)
    info = get_indicator_info(indicator_id)
    raw = await client.get_indicator_history(indicator_id, territory=ibge_code)
    points = clean_points(raw if isinstance(raw, list) else [])
    discarded = len(raw if isinstance(raw, list) else []) - len(points)
    limitations: list[str] = []
    if info is None:
        limitations.append(
            f"Indicador {indicator_id!r} não está no catálogo verificado do Data Hub — "
            "a projeção usa só a série devolvida pelo Hub, sem metadados confirmados."
        )
    if discarded:
        limitations.append(f"{discarded} ponto(s) descartado(s) (valor null/não numérico ou período inválido).")
    if info is not None and info.get("unit") in {"BRL"}:
        limitations.append("Valores monetários nominais — sem deflação (sem índice de preços no catálogo).")

    result = forecast_series(points, horizon, method=method)
    status = result["status"]
    chosen = result["method"]
    if status == "ineligible":
        limitations.append(result["reason"] or "Série inelegível.")
        backtest = None
        predicted: list = []
    else:
        backtest = result["backtest"]
        predicted = result["predicted"]
        if backtest is not None and backtest.get("rmse") is not None:
            limitations.append(
                f"Backtest temporal (treino {backtest['train_size']} obs., teste "
                f"{backtest['test_size']}): RMSE {backtest['rmse']:.4g}."
            )
    row = Forecast(
        ibge_code=ibge_code,
        indicator_id=indicator_id,
        method=chosen,
        model_version=MODEL_VERSION,
        horizon=horizon,
        status=status,
        observed=result["observed"],
        predicted=predicted,
        backtest=backtest,
        ineligibility_reason=result.get("reason"),
        methodology=METHODOLOGY_FORECAST,
        limitations=limitations,
    )
    session.add(row)
    await session.flush()
    return row


async def run_generate_forecasts(
    client: DataHubClient,
    engine: AsyncEngine,
    ibge_codes: list[str],
    indicator_id: str,
    horizon: int = 3,
    method: str | None = None,
) -> dict:
    """Gera projeções para vários municípios (endpoint e flow). Não usa AnalysisRun
    próprio: cada projeção já é um registro rastreável em ``forecasts``."""
    from ...infrastructure.database.models import AnalysisRun

    run_id = str(uuid.uuid4())
    started_at = _now()
    session_factory = get_session_factory(engine)
    results: list[dict] = []
    status = "completed"
    error: str | None = None
    async with session_factory() as session:
        run = AnalysisRun(
            id=uuid.UUID(run_id),
            kind="generate_forecasts",
            ibge_codes=list(ibge_codes),
            status="running",
            started_at=started_at,
        )
        session.add(run)
        await session.commit()
        try:
            for code in ibge_codes:
                row = await generate_forecast_for_municipality(
                    session, client, code, indicator_id, horizon, method
                )
                results.append(
                    {
                        "forecast_id": str(row.id),
                        "municipality_code": code,
                        "indicator_id": indicator_id,
                        "method": row.method,
                        "status": row.status,
                        "ineligibility_reason": row.ineligibility_reason,
                    }
                )
            await session.commit()
        except Exception as exc:  # registra a falha no run e propaga
            status = "failed"
            error = str(exc)
            await session.rollback()
            raise
        finally:
            finished_at = _now()
            stored = (
                await session.execute(select(AnalysisRun).where(AnalysisRun.id == uuid.UUID(run_id)))
            ).scalar_one()
            stored.status = status
            stored.error = error
            stored.finished_at = finished_at
            stored.summary = {
                "municipalities": list(ibge_codes),
                "indicator_id": indicator_id,
                "forecasts": results,
            }
            await session.commit()
    return {
        "run_id": run_id,
        "status": status,
        "municipalities": list(ibge_codes),
        "indicator_id": indicator_id,
        "forecasts": results,
        "started_at": started_at,
        "finished_at": finished_at,
    }


async def list_forecasts(session, *, municipality_code: str | None = None, indicator_id: str | None = None) -> list[Forecast]:
    query = select(Forecast).order_by(Forecast.created_at.desc())
    if municipality_code:
        validate_ibge_code(municipality_code)
        query = query.where(Forecast.ibge_code == municipality_code)
    if indicator_id:
        query = query.where(Forecast.indicator_id == indicator_id)
    return (await session.execute(query)).scalars().all()


def forecastable_today() -> list[dict]:
    """Indicadores projetáveis com as séries atuais (3 obs. anuais): só naive e SES.

    Lista informativa para o consumidor da API — não é projeção.
    """
    out = []
    for code in FORECASTABLE_INDICATORS:
        info = get_indicator_info(code) or {}
        out.append(
            {
                "indicator_id": code,
                "eligible_methods": ["naive", "exponential_smoothing"],
                "ineligible_methods": {
                    "linear": "exige pelo menos 4 observações",
                    "moving_average": "exige pelo menos 4 observações",
                    "arima": "exige pelo menos 20 observações e estacionariedade testável",
                },
                "unit": info.get("unit"),
                "source": info.get("source"),
            }
        )
    return out
