"""Banco próprio do Intelligence (SQLAlchemy async 2.0, PostgreSQL como alvo).

Tabelas próprias — NUNCA o banco do Data Hub, NUNCA Bronze/Silver/Gold:
- ``analysis_runs``: registro de cada execução de análise/refresh (rastreabilidade).
- ``data_availability``: snapshot de disponibilidade de um indicador por município
  (o que o refresh do Prefect escreve; upsert por (município, indicador)).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import CHAR, TypeDecorator


class GUID(TypeDecorator):
    """UUID portátil: UUID nativo no Postgres, CHAR(36) no SQLite (testes/smoke)."""

    impl = CHAR(36)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return value
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return uuid.UUID(str(value))


class Base(DeclarativeBase):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)  # ex.: refresh_data_availability
    ibge_codes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DataAvailability(Base):
    __tablename__ = "data_availability"
    __table_args__ = (UniqueConstraint("ibge_code", "indicator_code", name="uq_availability_municipality_indicator"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    indicator_code: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # available | unavailable | stale | partial
    reference_period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str | None] = mapped_column(String(128), nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class BenchmarkRun(Base):
    """Execução de benchmark persistida (Fase 2): o que foi comparado, com o quê e o resultado."""

    __tablename__ = "benchmark_runs"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    municipalities: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    indicators: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    reference_period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    normalization: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    methodology: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class EconomicAnalysis(Base):
    """Análise econômica processada (Fase 2): overview/trends/opportunities por município.

    Upsert por (município, kind): cada refresh substitui a análise anterior —
    sem duplicar Bronze/Silver/Gold do Hub, que não são tocados.
    """

    __tablename__ = "economic_analyses"
    __table_args__ = (
        UniqueConstraint("ibge_code", "kind", name="uq_economic_analysis_municipality_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)  # overview | trends | opportunities
    reference_period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    methodology: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TourismAnalysis(Base):
    """Análise turística processada (Fase 3): overview/supply/opportunities por município.

    Mesmo padrão da Fase 2 (upsert por município+kind). Demanda, perfil e
    sustentabilidade não são persistidas como valores — só a cobertura e as
    lacunas, que já constam no resultado serializado.
    """

    __tablename__ = "tourism_analyses"
    __table_args__ = (
        UniqueConstraint("ibge_code", "kind", name="uq_tourism_analysis_municipality_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)  # overview | supply | opportunities
    reference_period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    methodology: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class BusinessAnalysis(Base):
    """Análise empresarial processada (Fase 3): overview/segments/market-gaps por município."""

    __tablename__ = "business_analyses"
    __table_args__ = (
        UniqueConstraint("ibge_code", "kind", name="uq_business_analysis_municipality_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)  # overview | segments | market_gaps
    reference_period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    methodology: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class EducationAnalysis(Base):
    """Análise educacional processada (Fase 5): overview/institutions/courses/opportunities/skills_gap.

    Mesmo padrão das Fases 2–3 (upsert por município+kind). Como não há
    indicador educacional no catálogo, o resultado serializado registra a
    cobertura (0) e as lacunas — nunca valores inventados.
    """

    __tablename__ = "education_analyses"
    __table_args__ = (
        UniqueConstraint("ibge_code", "kind", name="uq_education_analysis_municipality_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)  # overview | institutions | courses | opportunities | skills_gap
    reference_period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    methodology: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class EnvironmentalAnalysis(Base):
    """Análise ambiental processada (Fase 5): overview/land_use/protected_areas/water/sustainability.

    O overview guarda o contexto territorial real (geometria/área/vizinhos);
    as demais análises guardam cobertura e lacunas. Nenhum diagnóstico
    ambiental conclusivo é persistido sem dados.
    """

    __tablename__ = "environmental_analyses"
    __table_args__ = (
        UniqueConstraint("ibge_code", "kind", name="uq_environmental_analysis_municipality_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)  # overview | land_use | protected_areas | water | sustainability
    reference_period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    methodology: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ScoreResult(Base):
    """Índice composto calculado e persistido (Fase 6): upsert por município+índice.

    Guarda metodologia versionada, pesos usados (dentro de ``result`` e
    ``components``), cobertura e contribuições — para que um score antigo
    continue interpretável mesmo depois de os pesos mudarem de versão.
    """

    __tablename__ = "score_results"
    __table_args__ = (
        UniqueConstraint("ibge_code", "index_id", name="uq_score_result_municipality_index"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    index_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    methodology_version: Mapped[str] = mapped_column(String(32), nullable=False)
    reference_region: Mapped[str] = mapped_column(String(64), nullable=False, default="vale-do-ribeira")
    reference_period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    coverage: Mapped[float | None] = mapped_column(nullable=True)
    score: Mapped[float | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="unavailable")
    components: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    limitations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    result: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Insight(Base):
    """Insight gerado por regra determinística (Fase 4).

    Deduplicação pela chave natural (município, regra, indicador, período):
    cada regra só produz um insight ativo por chave. Versionamento: ao
    regenerar, o insight ativo anterior é marcado ``superseded`` e um novo
    registro é criado com ``version`` incrementada — o histórico é preservado.
    Quando a condição deixa de existir, o insight vira ``expired``.
    ``indicator_id``/``reference_period`` vazios ("") significam "não
    aplicável a um único indicador/período" (ex.: concentração setorial).
    """

    __tablename__ = "insights"
    __table_args__ = (
        UniqueConstraint(
            "ibge_code",
            "rule_id",
            "indicator_id",
            "reference_period",
            "version",
            name="uq_insight_municipality_rule_indicator_period_version",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    indicator_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    reference_period: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    methodology: Mapped[str | None] = mapped_column(Text, nullable=True)
    limitations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OpportunityRecord(Base):
    """Oportunidade territorial (Fase 4): hipótese com evidências, nunca ordem de investimento.

    Mesmo padrão de versionamento dos insights: chave natural (município,
    regra), ``superseded`` ao regenerar com conteúdo diferente, ``expired``
    quando a evidência deixa de existir.
    """

    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint(
            "ibge_code", "rule_id", "version", name="uq_opportunity_municipality_rule_version"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    related_indicators: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    potentially_benefited_entities: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    recommendations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    limitations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    criteria_used: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class Forecast(Base):
    """Projeção estatística (Fase 7, experimental).

    Histórico de projeções: cada geração insere um registro novo (nunca
    sobrescreve projeções antigas — o passado projetado continua rastreável).
    ``observed`` e ``predicted`` são listas de pontos (período, valor);
    ``predicted`` traz ainda intervalo inferior/superior e ``kind``.
    ``status``: completed | ineligible (série insuficiente — sem projeção).
    """

    __tablename__ = "forecasts"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    indicator_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon: Mapped[int] = mapped_column(nullable=False, default=3)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed", index=True)
    observed: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    predicted: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    backtest: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ineligibility_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    methodology: Mapped[str | None] = mapped_column(Text, nullable=True)
    limitations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Report(Base):
    """Relatório estratégico (Fase 7): geração assíncrona com status.

    ``status``: pending | processing | completed | failed. O conteúdo
    (JSON estruturado) só existe quando completed; ``download`` devolve o
    mesmo JSON (CSV/PDF virão depois — ver docs/REPORTS.md). Relatórios de
    dimensões sem dados saem como relatório de lacunas, nunca como panorama
    inventado.
    """

    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    ibge_code: Mapped[str | None] = mapped_column(String(7), nullable=True, index=True)
    municipalities: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    template_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    content: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    coverage: Mapped[float | None] = mapped_column(nullable=True)
    limitations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
