"""0007_phase7 — tabelas de projeções e relatórios (Fase 7).

- ``forecasts``: histórico de projeções (município, indicador, método,
  versão do modelo, horizonte, status, observado/previsto, backtest,
  motivo de inelegibilidade, metodologia, limitações). Cada geração insere
  um registro novo — o passado projetado continua rastreável.
- ``reports``: relatórios estratégicos com geração assíncrona (status
  pending | processing | completed | failed) e conteúdo JSON estruturado.

Revision ID: 0007_phase7
Revises: 0006_phase6
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_phase7"
down_revision = "0006_phase6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "forecasts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ibge_code", sa.String(length=7), nullable=False),
        sa.Column("indicator_id", sa.String(length=128), nullable=False),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("model_version", sa.String(length=32), nullable=False),
        sa.Column("horizon", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("observed", sa.JSON(), nullable=False),
        sa.Column("predicted", sa.JSON(), nullable=False),
        sa.Column("backtest", sa.JSON(), nullable=True),
        sa.Column("ineligibility_reason", sa.Text(), nullable=True),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_forecasts_ibge_code", "forecasts", ["ibge_code"])
    op.create_index("ix_forecasts_indicator_id", "forecasts", ["indicator_id"])
    op.create_index("ix_forecasts_status", "forecasts", ["status"])
    op.create_table(
        "reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ibge_code", sa.String(length=7), nullable=True),
        sa.Column("municipalities", sa.JSON(), nullable=False),
        sa.Column("template_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("content", sa.JSON(), nullable=True),
        sa.Column("coverage", sa.Float(), nullable=True),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reports_ibge_code", "reports", ["ibge_code"])
    op.create_index("ix_reports_template_id", "reports", ["template_id"])
    op.create_index("ix_reports_status", "reports", ["status"])


def downgrade() -> None:
    op.drop_index("ix_reports_status", table_name="reports")
    op.drop_index("ix_reports_template_id", table_name="reports")
    op.drop_index("ix_reports_ibge_code", table_name="reports")
    op.drop_table("reports")
    op.drop_index("ix_forecasts_status", table_name="forecasts")
    op.drop_index("ix_forecasts_indicator_id", table_name="forecasts")
    op.drop_index("ix_forecasts_ibge_code", table_name="forecasts")
    op.drop_table("forecasts")
