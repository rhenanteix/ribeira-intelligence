"""Flow Prefect: refresh de análises educacionais e ambientais (Fase 5).

Idempotente e reexecutável: para cada município, as análises (educação:
overview, institutions, courses, opportunities, skills_gap; meio ambiente:
overview, land_use, protected_areas, water, sustainability) são substituídas
(delete + insert por município+kind) e a execução é registrada em
``analysis_runs``. Como não há indicadores educacionais/ambientais no
catálogo, o que é persistido é a cobertura e as lacunas documentadas (e, no
overview ambiental, o contexto territorial real). Não roda por padrão —
agende no Prefect ou rode via
``python -m ribeira_intelligence.workflows.refresh_education_environmental``.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone

from prefect import flow, task
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine

from ..clients.data_hub.client import DataHubClient
from ..core.dependencies import build_data_hub_client
from ..infrastructure.database.models import (
    AnalysisRun,
    EducationAnalysis,
    EnvironmentalAnalysis,
)
from ..infrastructure.database.session import get_engine, get_session_factory
from ..modules.education.service import (
    get_courses as get_education_courses,
)
from ..modules.education.service import (
    get_institutions as get_education_institutions,
)
from ..modules.education.service import (
    get_opportunities as get_education_opportunities,
)
from ..modules.education.service import (
    get_overview as get_education_overview,
)
from ..modules.education.service import (
    get_skills_gap as get_education_skills_gap,
)
from ..modules.environmental.service import (
    get_land_use as get_environmental_land_use,
)
from ..modules.environmental.service import (
    get_overview as get_environmental_overview,
)
from ..modules.environmental.service import (
    get_protected_areas as get_environmental_protected_areas,
)
from ..modules.environmental.service import (
    get_sustainability as get_environmental_sustainability,
)
from ..modules.environmental.service import (
    get_water as get_environmental_water,
)

logger = logging.getLogger(__name__)

DEFAULT_MUNICIPALITIES = ["3542602", "3514809"]  # Registro/SP e Eldorado/SP


async def run_education_environmental_refresh(
    client: DataHubClient, engine: AsyncEngine, ibge_codes: list[str]
) -> dict:
    """Lógica do refresh (usada pelo flow Prefect)."""
    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc)
    session_factory = get_session_factory(engine)
    analyses_written = 0
    status = "completed"
    error: str | None = None

    async with session_factory() as session:
        run = AnalysisRun(
            id=uuid.UUID(run_id),
            kind="refresh_education_environmental_analyses",
            ibge_codes=list(ibge_codes),
            status="running",
            started_at=started_at,
        )
        session.add(run)
        await session.commit()
        try:
            for code in ibge_codes:
                education = (
                    ("overview", await get_education_overview(client, code)),
                    ("institutions", await get_education_institutions(client, code)),
                    ("courses", await get_education_courses(client, code)),
                    ("opportunities", await get_education_opportunities(client, code)),
                    ("skills_gap", await get_education_skills_gap(client, code)),
                )
                environmental = (
                    ("overview", await get_environmental_overview(client, code)),
                    ("land_use", await get_environmental_land_use(client, code)),
                    ("protected_areas", await get_environmental_protected_areas(client, code)),
                    ("water", await get_environmental_water(client, code)),
                    ("sustainability", await get_environmental_sustainability(client, code)),
                )
                for kind, result in education:
                    await session.execute(
                        delete(EducationAnalysis).where(
                            EducationAnalysis.ibge_code == code,
                            EducationAnalysis.kind == kind,
                        )
                    )
                    session.add(
                        EducationAnalysis(
                            ibge_code=code,
                            kind=kind,
                            reference_period=None,
                            methodology=getattr(result, "methodology", None),
                            result=result.model_dump(mode="json"),
                        )
                    )
                    analyses_written += 1
                for kind, result in environmental:
                    await session.execute(
                        delete(EnvironmentalAnalysis).where(
                            EnvironmentalAnalysis.ibge_code == code,
                            EnvironmentalAnalysis.kind == kind,
                        )
                    )
                    session.add(
                        EnvironmentalAnalysis(
                            ibge_code=code,
                            kind=kind,
                            reference_period=None,
                            methodology=getattr(result, "methodology", None),
                            result=result.model_dump(mode="json"),
                        )
                    )
                    analyses_written += 1
                logger.info("análises de educação/meio ambiente atualizadas: %s", code)
            await session.commit()
        except Exception as exc:  # registra a falha no run e propaga
            status = "failed"
            error = str(exc)
            await session.rollback()
            logger.exception("falha no refresh de análises de educação/meio ambiente")
            raise
        finally:
            finished_at = datetime.now(timezone.utc)
            result = await session.execute(select(AnalysisRun).where(AnalysisRun.id == uuid.UUID(run_id)))
            stored = result.scalar_one()
            stored.status = status
            stored.error = error
            stored.finished_at = finished_at
            stored.summary = {
                "municipalities": list(ibge_codes),
                "analyses_written": analyses_written,
            }
            await session.commit()

    return {
        "run_id": run_id,
        "status": status,
        "municipalities": list(ibge_codes),
        "analyses_written": analyses_written,
        "started_at": started_at,
        "finished_at": finished_at,
    }


@task(name="refresh-education-environmental-analyses", retries=1)
def _refresh_sync(ibge_codes: list[str]) -> dict:
    client = build_data_hub_client()
    try:
        return asyncio.run(
            run_education_environmental_refresh(client=client, engine=get_engine(), ibge_codes=ibge_codes)
        )
    finally:
        asyncio.run(client.aclose())


@flow(name="refresh-education-environmental-analyses")
def refresh_education_environmental_analyses_flow(ibge_codes: list[str] | None = None) -> dict:
    """Flow Prefect — agende com o deployment do Prefect (ver docs/DEPLOYMENT.md)."""
    return _refresh_sync(ibge_codes or DEFAULT_MUNICIPALITIES)


if __name__ == "__main__":
    print(refresh_education_environmental_analyses_flow())
