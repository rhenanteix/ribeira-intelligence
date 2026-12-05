"""Insights Engine — serviço (Fase 4).

- ``collect_evidence`` + ``generate_insight_drafts`` produzem os insights;
- a persistência resolve deduplicação (chave natural), versionamento
  (``superseded`` + versão incrementada quando o conteúdo muda) e expiração
  (a condição deixou de existir → ``expired``). Regenerar com os mesmos dados
  não duplica nada: o conteúdo igual só atualiza ``generated_at``/``expires_at``.
- Leitura (GET) consulta o banco próprio — insights só existem depois de
  gerados (POST /insights/generate ou flow Prefect).
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from ...clients.data_hub.client import DataHubClient
from ...domain.entities import validate_ibge_code
from ...infrastructure.database.models import AnalysisRun, Insight
from ...infrastructure.database.session import get_session_factory
from ...schemas import EvidenceItem, InsightResponse
from .evidence import collect_evidence
from .rules import METHODOLOGY_INSIGHTS, RULES_VERSION, InsightDraft, generate_insight_drafts

INSIGHT_TTL_DAYS = 90
DEFAULT_MUNICIPALITIES = ["3542602", "3514809"]  # Registro/SP e Eldorado/SP


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fingerprint(draft: InsightDraft) -> str:
    """Conteúdo canônico do insight — igual => regeneração não cria nova versão."""
    return json.dumps(
        {
            "title": draft.title,
            "description": draft.description,
            "severity": draft.severity,
            "category": draft.category,
            "type": draft.type,
            "evidence": draft.evidence,
            "limitations": draft.limitations,
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )


def _row_fingerprint(row: Insight) -> str:
    return json.dumps(
        {
            "title": row.title,
            "description": row.description,
            "severity": row.severity,
            "category": row.category,
            "type": row.type,
            "evidence": row.evidence,
            "limitations": row.limitations,
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )


def insight_to_response(row: Insight) -> InsightResponse:
    return InsightResponse(
        id=str(row.id),
        municipality_code=row.ibge_code,
        category=row.category,
        type=row.type,
        rule_id=row.rule_id,
        rule_version=row.rule_version,
        version=row.version,
        title=row.title,
        description=row.description,
        severity=row.severity,
        indicator_id=row.indicator_id or None,
        reference_period=row.reference_period or None,
        evidence=[EvidenceItem(**e) for e in (row.evidence or [])],
        methodology=row.methodology or METHODOLOGY_INSIGHTS,
        limitations=list(row.limitations or []),
        status=row.status,
        generated_at=row.generated_at,
        expires_at=row.expires_at,
    )


async def _sync_insights(
    session: AsyncSession, ibge_code: str, drafts: list[InsightDraft], now: datetime
) -> dict[str, int]:
    """Sincroniza os insights ativos de um município com os drafts gerados.

    Retorna contagens: generated (novos ou nova versão), superseded, expired.
    """
    existing = (
        await session.execute(
            select(Insight).where(Insight.ibge_code == ibge_code, Insight.status == "active")
        )
    ).scalars().all()
    by_key: dict[tuple[str, str, str], Insight] = {
        (row.rule_id, row.indicator_id, row.reference_period): row for row in existing
    }
    new_keys = {d.dedup_key for d in drafts}
    counts = {"generated": 0, "superseded": 0, "expired": 0}
    for draft in drafts:
        old = by_key.get(draft.dedup_key)
        if old is not None and _row_fingerprint(old) == _fingerprint(draft):
            # Conteúdo igual: só renova o carimbo temporal, sem nova versão.
            old.generated_at = now
            old.expires_at = now + timedelta(days=INSIGHT_TTL_DAYS)
            continue
        if old is not None:
            old.status = "superseded"
            counts["superseded"] += 1
            version = old.version + 1
        else:
            version = 1
        session.add(
            Insight(
                ibge_code=ibge_code,
                category=draft.category,
                type=draft.type,
                rule_id=draft.rule_id,
                rule_version=RULES_VERSION,
                version=version,
                title=draft.title,
                description=draft.description,
                severity=draft.severity,
                indicator_id=draft.indicator_id or "",
                reference_period=draft.reference_period or "",
                evidence=draft.evidence,
                methodology=METHODOLOGY_INSIGHTS,
                limitations=draft.limitations,
                status="active",
                generated_at=now,
                expires_at=now + timedelta(days=INSIGHT_TTL_DAYS),
            )
        )
        counts["generated"] += 1
    for key, row in by_key.items():
        if key not in new_keys:
            # A condição deixou de existir: o insight expira, com histórico.
            row.status = "expired"
            counts["expired"] += 1
    return counts


async def generate_insights_for_municipality(
    session: AsyncSession, client: DataHubClient, ibge_code: str, now: datetime | None = None
) -> dict[str, int]:
    """Gera (e sincroniza) os insights de um município a partir do Data Hub."""
    validate_ibge_code(ibge_code)
    moment = now or _now()
    bundle = await collect_evidence(client, ibge_code)
    drafts = generate_insight_drafts(bundle, current_year=moment.year)
    return await _sync_insights(session, ibge_code, drafts, moment)


async def run_generate_insights(
    client: DataHubClient, engine: AsyncEngine, ibge_codes: list[str]
) -> dict:
    """Geração de insights com registro em ``analysis_runs`` (usada pelo endpoint e pelo flow)."""
    run_id = str(uuid.uuid4())
    started_at = _now()
    session_factory = get_session_factory(engine)
    totals = {"generated": 0, "superseded": 0, "expired": 0}
    status = "completed"
    error: str | None = None
    async with session_factory() as session:
        run = AnalysisRun(
            id=uuid.UUID(run_id),
            kind="generate_insights",
            ibge_codes=list(ibge_codes),
            status="running",
            started_at=started_at,
        )
        session.add(run)
        await session.commit()
        try:
            for code in ibge_codes:
                counts = await generate_insights_for_municipality(session, client, code, started_at)
                for key in totals:
                    totals[key] += counts[key]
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
            stored.summary = {"municipalities": list(ibge_codes), **totals}
            await session.commit()
    return {
        "run_id": run_id,
        "status": status,
        "municipalities": list(ibge_codes),
        "insights_generated": totals["generated"],
        "insights_superseded": totals["superseded"],
        "insights_expired": totals["expired"],
        "opportunities_generated": 0,
        "opportunities_superseded": 0,
        "opportunities_expired": 0,
        "started_at": started_at,
        "finished_at": finished_at,
    }


async def list_insights(
    session: AsyncSession,
    *,
    municipality_code: str | None = None,
    category: str | None = None,
    type: str | None = None,
    severity: str | None = None,
    status: str = "active",
) -> list[Insight]:
    query = select(Insight)
    if municipality_code:
        validate_ibge_code(municipality_code)
        query = query.where(Insight.ibge_code == municipality_code)
    if category:
        query = query.where(Insight.category == category)
    if type:
        query = query.where(Insight.type == type)
    if severity:
        query = query.where(Insight.severity == severity)
    if status:
        query = query.where(Insight.status == status)
    # Priorização: severidade (high > medium > low), depois mais recente.
    rows = (await session.execute(query)).scalars().all()
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(rows, key=lambda r: (order.get(r.severity, 3), -(r.generated_at.timestamp() if r.generated_at else 0)))
