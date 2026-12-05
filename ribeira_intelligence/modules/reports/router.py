"""Rotas do Reports Engine (Fase 7).

Geração assíncrona: ``POST /reports/generate`` cria o relatório como
``pending`` e agenda a geração em background (``BackgroundTasks``); o status
é consultado em ``GET /reports/{id}/status`` e o conteúdo em
``GET /reports/{id}``. O download devolve o JSON estruturado (CSV/PDF virão
depois — ver docs/REPORTS.md).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from ...clients.data_hub.client import DataHubClient
from ...core.dependencies import get_data_hub_client
from ...core.exceptions import IntelligenceError
from ...core.security import require_write_key
from ...domain.entities import validate_ibge_code
from ...infrastructure.database.models import Report
from ...infrastructure.database.session import get_engine, get_session_factory
from ...schemas import (
    ReportGenerateRequest,
    ReportResponse,
    ReportStatusResponse,
    ReportTemplate,
    SourceInfo,
)
from ..territorial.regions import region_codes
from . import service
from .service import DEFAULT_REGION
from .templates import REPORT_TEMPLATES

router = APIRouter(prefix="/reports", tags=["reports"])


def _engine(request: Request):
    return getattr(request.app.state, "db_engine", None) or get_engine()


def _source() -> SourceInfo:
    return SourceInfo(source="ribeira-data-hub")


@router.get("/templates", response_model=list[ReportTemplate])
async def list_templates() -> list[ReportTemplate]:
    return [
        ReportTemplate(
            template_id=template_id,
            title=tpl["title"],
            description=tpl["description"],
            dimensions=list(tpl["dimensions"]),
            requires_data=bool(tpl["requires_data"]),
        )
        for template_id, tpl in REPORT_TEMPLATES.items()
    ]


@router.post(
    "/generate",
    response_model=ReportResponse,
    dependencies=[Depends(require_write_key)],
)
async def generate(
    request: Request,
    background_tasks: BackgroundTasks,
    body: ReportGenerateRequest,
    client: DataHubClient = Depends(get_data_hub_client),
) -> ReportResponse:
    template = REPORT_TEMPLATES.get(body.template_id)
    if template is None:
        raise IntelligenceError(
            f"Template desconhecido: {body.template_id!r}.",
            code="unknown_report_template",
            status_code=422,
        )
    if template["requires_municipality"]:
        if not body.municipality_code:
            raise IntelligenceError(
                f"O template {body.template_id!r} exige municipality_code.",
                code="municipality_required",
                status_code=422,
            )
        validate_ibge_code(body.municipality_code)
    codes = list(body.municipalities or [])
    if body.municipality_code:
        codes = [body.municipality_code] + [c for c in codes if c != body.municipality_code]
    for code in codes:
        validate_ibge_code(code)
    if body.template_id == "comparativo-regional" and not codes:
        codes = region_codes(DEFAULT_REGION)

    factory = get_session_factory(_engine(request))
    async with factory() as session:
        row = Report(
            ibge_code=body.municipality_code,
            municipalities=codes,
            template_id=body.template_id,
            title=template["title"],
            status="pending",
        )
        session.add(row)
        await session.commit()
        await session.refresh(row)
        report_id = row.id
    background_tasks.add_task(service.run_report_generation, _engine(request), client, report_id)
    async with factory() as session:
        row = (await session.execute(select(Report).where(Report.id == report_id))).scalar_one()
        return ReportResponse(**service.report_to_response(row))


@router.get("/{report_id}", response_model=ReportResponse)
async def get_one(
    request: Request,
    report_id: str = Path(..., description="UUID do relatório"),
) -> ReportResponse:
    parsed = _parse_uuid(report_id)
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        row = (await session.execute(select(Report).where(Report.id == parsed))).scalar_one_or_none()
    if row is None:
        raise IntelligenceError("Relatório não encontrado.", code="report_not_found", status_code=404)
    return ReportResponse(**service.report_to_response(row))


@router.get("/{report_id}/status", response_model=ReportStatusResponse)
async def get_status(
    request: Request,
    report_id: str = Path(..., description="UUID do relatório"),
) -> ReportStatusResponse:
    parsed = _parse_uuid(report_id)
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        row = (await session.execute(select(Report).where(Report.id == parsed))).scalar_one_or_none()
    if row is None:
        raise IntelligenceError("Relatório não encontrado.", code="report_not_found", status_code=404)
    return ReportStatusResponse(
        id=str(row.id),
        template_id=row.template_id,
        status=row.status,
        error=row.error,
        created_at=row.created_at,
        finished_at=row.finished_at,
    )


@router.get("/{report_id}/download")
async def download(
    request: Request,
    report_id: str = Path(..., description="UUID do relatório"),
):
    parsed = _parse_uuid(report_id)
    factory = get_session_factory(_engine(request))
    async with factory() as session:
        row = (await session.execute(select(Report).where(Report.id == parsed))).scalar_one_or_none()
    if row is None:
        raise IntelligenceError("Relatório não encontrado.", code="report_not_found", status_code=404)
    if row.status != "completed" or not row.content:
        raise IntelligenceError(
            f"Relatório ainda não está pronto (status: {row.status}).",
            code="report_not_ready",
            status_code=409,
        )
    return JSONResponse(
        content=dict(row.content),
        headers={
            "Content-Disposition": f'attachment; filename="relatorio-{row.template_id}-{row.id}.json"',
            "X-Report-Format": "json",
        },
    )


def _parse_uuid(report_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(report_id)
    except ValueError:
        raise IntelligenceError(
            f"Relatório inválido: {report_id!r}. Esperado: UUID.",
            code="invalid_report_id",
            status_code=422,
        )
