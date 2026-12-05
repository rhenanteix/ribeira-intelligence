"""Opportunity Engine — serviço (Fase 4).

- Coleta o mesmo pacote de evidências dos insights (``insights.evidence``);
- enriquece as hipóteses das Fases 2–3 (econômico, turístico, lacunas de
  mercado) e aplica a regra transversal (crescimento do PIB + baixa oferta
  turística);
- persiste com o mesmo padrão dos insights: deduplicação por regra,
  versionamento (``superseded`` quando o conteúdo muda) e expiração (a
  evidência deixou de existir → ``expired``).

Categorias sem evidência suficiente (educação, qualificação profissional,
transformação digital, infraestrutura, sustentabilidade) NÃO geram
oportunidades — aparecem em ``unavailable`` na resposta da lista.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ...clients.data_hub.client import DataHubClient
from ...domain.entities import validate_ibge_code
from ...infrastructure.database.models import AnalysisRun, OpportunityRecord
from ...infrastructure.database.session import get_session_factory
from ...schemas import EvidenceItem, UnavailableIndicator
from ...schemas import OpportunityRecord as OpportunityRecordSchema
from ..business import service as business_service
from ..economic import service as economic_service
from ..insights.evidence import collect_evidence
from ..insights.service import DEFAULT_MUNICIPALITIES as DEFAULT_MUNICIPALITIES
from ..insights.service import _now
from ..tourism import service as tourism_service
from .rules import (
    METHODOLOGY_OPPORTUNITIES as METHODOLOGY_OPPORTUNITIES,
)
from .rules import (
    RULES_VERSION,
    OpportunityDraft,
    build_opportunity_drafts,
)

OPPORTUNITY_TTL_DAYS = 90

# Categorias do spec §16 sem evidência suficiente no catálogo atual.
UNAVAILABLE_OPPORTUNITY_CATEGORIES: list[dict[str, object]] = [
    {
        "code": "education",
        "name": "Educação",
        "required_sources": ["Rota Universitária / INEP"],
        "reason": "not_in_data_hub_catalog",
        "note": "Demanda educacional e oferta de cursos dependem da Fase 5 (Education Intelligence).",
    },
    {
        "code": "qualification",
        "name": "Qualificação profissional",
        "required_sources": ["CAGED/RAIS", "Ribeira Readiness"],
        "reason": "not_in_data_hub_catalog",
        "note": "Sem dados de emprego e de diagnóstico por empresa, nenhuma lacuna de qualificação pode ser medida.",
    },
    {
        "code": "digital_transformation",
        "name": "Transformação digital",
        "required_sources": ["Ribeira Readiness"],
        "reason": "not_in_data_hub_catalog",
        "note": "Maturidade digital por empresa depende dos diagnósticos do Readiness, ainda sem integração.",
    },
    {
        "code": "infrastructure",
        "name": "Infraestrutura",
        "required_sources": ["Inventários municipais", "SICONFI"],
        "reason": "not_in_data_hub_catalog",
        "note": "Sem indicadores de infraestrutura no catálogo atual.",
    },
    {
        "code": "sustainability",
        "name": "Sustentabilidade",
        "required_sources": ["Ribeira Sustain", "Inventários municipais"],
        "reason": "not_in_data_hub_catalog",
        "note": "Sem indicadores ambientais no catálogo atual; depende da Fase 5.",
    },
]


def unavailable_opportunity_categories() -> list[UnavailableIndicator]:
    return [
        UnavailableIndicator(
            code=str(item["code"]),
            name=str(item.get("name")),
            reason=str(item.get("reason")),
            required_sources=[str(s) for s in item.get("required_sources", [])],
            note=str(item.get("note")) if item.get("note") else None,
        )
        for item in UNAVAILABLE_OPPORTUNITY_CATEGORIES
    ]


def _fingerprint(draft: OpportunityDraft) -> str:
    return json.dumps(
        {
            "title": draft.title,
            "description": draft.description,
            "priority": draft.priority,
            "category": draft.category,
            "evidence": draft.evidence,
            "recommendations": draft.recommendations,
            "limitations": draft.limitations,
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )


def _row_fingerprint(row: OpportunityRecord) -> str:
    return json.dumps(
        {
            "title": row.title,
            "description": row.description,
            "priority": row.priority,
            "category": row.category,
            "evidence": row.evidence,
            "recommendations": row.recommendations,
            "limitations": row.limitations,
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )


def opportunity_to_response(row: OpportunityRecord) -> OpportunityRecordSchema:
    return OpportunityRecordSchema(
        id=str(row.id),
        municipality_code=row.ibge_code,
        category=row.category,
        rule_id=row.rule_id,
        rule_version=row.rule_version,
        version=row.version,
        title=row.title,
        description=row.description,
        evidence=[EvidenceItem(**e) for e in (row.evidence or [])],
        related_indicators=list(row.related_indicators or []),
        potentially_benefited_entities=list(row.potentially_benefited_entities or []),
        recommendations=list(row.recommendations or []),
        limitations=list(row.limitations or []),
        priority=row.priority,
        criteria_used=row.criteria_used or "",
        status=row.status,
        generated_at=row.generated_at,
        expires_at=row.expires_at,
    )


async def _sync_opportunities(
    session: AsyncSession, ibge_code: str, drafts: list[OpportunityDraft], now: datetime
) -> dict[str, int]:
    existing = (
        await session.execute(
            select(OpportunityRecord).where(
                OpportunityRecord.ibge_code == ibge_code, OpportunityRecord.status == "active"
            )
        )
    ).scalars().all()
    by_key: dict[str, OpportunityRecord] = {row.rule_id: row for row in existing}
    new_keys = {d.dedup_key for d in drafts}
    counts = {"generated": 0, "superseded": 0, "expired": 0}
    for draft in drafts:
        old = by_key.get(draft.dedup_key)
        if old is not None and _row_fingerprint(old) == _fingerprint(draft):
            old.generated_at = now
            old.expires_at = now + timedelta(days=OPPORTUNITY_TTL_DAYS)
            continue
        if old is not None:
            old.status = "superseded"
            counts["superseded"] += 1
            version = old.version + 1
        else:
            version = 1
        session.add(
            OpportunityRecord(
                ibge_code=ibge_code,
                category=draft.category,
                rule_id=draft.rule_id,
                rule_version=RULES_VERSION,
                version=version,
                title=draft.title,
                description=draft.description,
                evidence=draft.evidence,
                related_indicators=draft.related_indicators,
                potentially_benefited_entities=draft.potentially_benefited_entities,
                recommendations=draft.recommendations,
                limitations=draft.limitations,
                priority=draft.priority,
                criteria_used=draft.criteria_used,
                status="active",
                generated_at=now,
                expires_at=now + timedelta(days=OPPORTUNITY_TTL_DAYS),
            )
        )
        counts["generated"] += 1
    for key, row in by_key.items():
        if key not in new_keys:
            row.status = "expired"
            counts["expired"] += 1
    return counts


async def generate_opportunities_for_municipality(
    session: AsyncSession, client: DataHubClient, ibge_code: str, now: datetime | None = None
) -> dict[str, int]:
    """Gera (e sincroniza) as oportunidades de um município."""
    validate_ibge_code(ibge_code)
    moment = now or _now()
    bundle = await collect_evidence(client, ibge_code)
    economic_opps = (await economic_service.get_opportunities(client, ibge_code)).opportunities
    tourism_opps = (await tourism_service.get_opportunities(client, ibge_code)).opportunities
    business_gaps = (await business_service.get_market_gaps(client, ibge_code)).gaps
    drafts = build_opportunity_drafts(bundle, economic_opps, tourism_opps, business_gaps)
    return await _sync_opportunities(session, ibge_code, drafts, moment)


async def run_generate_opportunities(
    client: DataHubClient, engine: AsyncEngine, ibge_codes: list[str]
) -> dict:
    """Geração de oportunidades com registro em ``analysis_runs``."""
    run_id = str(uuid.uuid4())
    started_at = _now()
    session_factory = get_session_factory(engine)
    totals = {"generated": 0, "superseded": 0, "expired": 0}
    status = "completed"
    error: str | None = None
    async with session_factory() as session:
        run = AnalysisRun(
            id=uuid.UUID(run_id),
            kind="generate_opportunities",
            ibge_codes=list(ibge_codes),
            status="running",
            started_at=started_at,
        )
        session.add(run)
        await session.commit()
        try:
            for code in ibge_codes:
                counts = await generate_opportunities_for_municipality(session, client, code, started_at)
                for key in totals:
                    totals[key] += counts[key]
            await session.commit()
        except Exception as exc:  # registra a falha no run e propaga
            status = "failed"
            error = str(exc)
            await session.rollback()
            raise
        finally:
            finished_at = datetime.now(timezone.utc)
            stored = (
                await session.execute(select(AnalysisRun).where(AnalysisRun.id == uuid.UUID(run_id)))
            ).scalar_one()
            stored.status = status
            stored.error = error
            stored.finished_at = finished_at
            stored.summary = {"municipalities": list(ibge_codes), **totals}
            await session.commit()
    return {
        "run_id": run_id,
        "status": status,
        "municipalities": list(ibge_codes),
        "insights_generated": 0,
        "insights_superseded": 0,
        "insights_expired": 0,
        "opportunities_generated": totals["generated"],
        "opportunities_superseded": totals["superseded"],
        "opportunities_expired": totals["expired"],
        "started_at": started_at,
        "finished_at": finished_at,
    }


async def list_opportunities(
    session: AsyncSession,
    *,
    municipality_code: str | None = None,
    category: str | None = None,
    priority: str | None = None,
    status: str = "active",
) -> list[OpportunityRecord]:
    query = select(OpportunityRecord)
    if municipality_code:
        validate_ibge_code(municipality_code)
        query = query.where(OpportunityRecord.ibge_code == municipality_code)
    if category:
        query = query.where(OpportunityRecord.category == category)
    if priority:
        query = query.where(OpportunityRecord.priority == priority)
    if status:
        query = query.where(OpportunityRecord.status == status)
    rows = (await session.execute(query)).scalars().all()
    order = {"medium": 0, "low": 1}
    return sorted(rows, key=lambda r: (order.get(r.priority, 2), -(r.generated_at.timestamp() if r.generated_at else 0)))
