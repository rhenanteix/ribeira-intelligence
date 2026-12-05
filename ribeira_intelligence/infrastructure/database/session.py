"""Engine/sessão async. O engine é criado a partir de ``DATABASE_URL``.

Em testes, o engine pode ser substituído via ``app.state.db_engine``.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from ...core.config import get_settings

_engine: AsyncEngine | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    return _engine


def get_session_factory(engine: AsyncEngine | None = None) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine or get_engine(), expire_on_commit=False)


async def check_database(engine: AsyncEngine | None = None) -> bool:
    """SELECT 1 — usado pelo /ready. False quando o banco está fora."""
    eng = engine or get_engine()
    try:
        async with eng.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


# Revisão head do Alembic (Fase 8). Atualizar a cada nova migration.
EXPECTED_HEAD_REVISION = "0007_phase7"


async def check_migrations(engine: AsyncEngine | None = None) -> dict[str, object]:
    """Verifica a revisão aplicada (tabela ``alembic_version``) vs o head.

    Devolve ``{"applied": <rev>|None, "expected": <head>, "ok": bool, "detail": str|None}``.
    Sem a tabela (banco sem migrations), ``ok`` é False — o /ready fica
    ``degraded`` e o detalhe diz o que falta. Não levanta exceção.
    """
    eng = engine or get_engine()
    try:
        async with eng.connect() as conn:
            row = (await conn.execute(text("SELECT version_num FROM alembic_version"))).first()
    except Exception as exc:
        return {
            "applied": None,
            "expected": EXPECTED_HEAD_REVISION,
            "ok": False,
            "detail": f"Tabela alembic_version indisponível ({type(exc).__name__}) — rode alembic upgrade head.",
        }
    if row is None:
        return {
            "applied": None,
            "expected": EXPECTED_HEAD_REVISION,
            "ok": False,
            "detail": "Nenhuma revisão aplicada — rode alembic upgrade head.",
        }
    applied = str(row[0])
    ok = applied == EXPECTED_HEAD_REVISION
    return {
        "applied": applied,
        "expected": EXPECTED_HEAD_REVISION,
        "ok": ok,
        "detail": None if ok else f"Revisão aplicada ({applied}) difere do head ({EXPECTED_HEAD_REVISION}) — rode alembic upgrade head.",
    }


async def dispose_engine() -> None:
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None
