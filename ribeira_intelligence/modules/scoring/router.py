"""Rotas do Scoring Engine (Fase 6).

Leitura (GET) calcula ao vivo a partir do Hub; ``POST /scores/calculate``
(protegido por API key quando ``API_KEY`` está configurada) persiste o
resultado em ``score_results``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Request

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...core.exceptions import IntelligenceError
from ...core.security import require_write_key
from ...domain.entities import validate_ibge_code
from ...infrastructure.database.session import get_engine
from ...schemas import (
    CalculateScoresRequest,
    CalculateScoresResponse,
    IndexScoreResponse,
    ScoreCatalogResponse,
    ScoreMethodologyResponse,
    ScoresListResponse,
    SourceInfo,
)
from . import persistence, service
from .catalog import get_index

router = APIRouter(prefix="/scores", tags=["scoring"])


def _engine(request: Request):
    return getattr(request.app.state, "db_engine", None) or get_engine()


def _source() -> SourceInfo:
    return SourceInfo(source="ribeira-data-hub")


@router.get("/catalog", response_model=ScoreCatalogResponse)
async def catalog() -> ScoreCatalogResponse:
    return service.get_catalog()


@router.get("/{index_id}/methodology", response_model=ScoreMethodologyResponse)
async def methodology(
    index_id: str = Path(..., description="ID do índice (ex.: ribeira-economic-index)"),
) -> ScoreMethodologyResponse:
    return service.get_methodology(index_id)


@router.get("/{ibge_code}", response_model=ScoresListResponse)
async def all_scores(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> ScoresListResponse:
    validate_ibge_code(ibge_code)
    indices = await service.compute_all_indices(client, ibge_code)
    return ScoresListResponse(ibge_code=ibge_code, indices=indices, source=_source())


@router.get("/{ibge_code}/{index_id}", response_model=IndexScoreResponse)
async def one_score(
    ibge_code: str = Path(..., description="Código IBGE com 7 dígitos"),
    index_id: str = Path(..., description="ID do índice"),
    client: DataHubClient = Depends(get_data_hub_client),
) -> IndexScoreResponse:
    validate_ibge_code(ibge_code)
    definition = get_index(index_id)
    if definition is None:
        raise IntelligenceError(
            f"Índice desconhecido: {index_id!r}.",
            code="index_not_found",
            status_code=404,
        )
    return await service.compute_index(client, ibge_code, definition)


@router.post(
    "/calculate",
    response_model=CalculateScoresResponse,
    dependencies=[Depends(require_write_key)],
)
async def calculate(
    request: Request,
    body: CalculateScoresRequest,
    client: DataHubClient = Depends(get_data_hub_client),
) -> CalculateScoresResponse:
    codes = body.municipalities or ["3542602", "3514809"]
    for code in codes:
        validate_ibge_code(code)
    if body.index_ids:
        for index_id in body.index_ids:
            if get_index(index_id) is None:
                raise IntelligenceError(
                    f"Índice desconhecido: {index_id!r}.",
                    code="index_not_found",
                    status_code=404,
                )
    result = await persistence.run_calculate_scores(
        client=client,
        engine=_engine(request),
        ibge_codes=codes,
        index_ids=body.index_ids,
    )
    return CalculateScoresResponse(**result)
