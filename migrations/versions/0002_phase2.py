"""0002_phase2 — tabelas de análises processadas da Fase 2.

- ``benchmark_runs``: cada comparação territorial persistida.
- ``economic_analyses``: análises econômicas processadas por município/kind.

Revision ID: 0002_phase2
Revises: 0001_initial
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_phase2"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "benchmark_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("municipalities", sa.JSON(), nullable=False),
        sa.Column("indicators", sa.JSON(), nullable=False),
        sa.Column("reference_period", sa.String(length=64), nullable=True),
        sa.Column("normalization", sa.String(length=32), nullable=False),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "economic_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ibge_code", sa.String(length=7), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("reference_period", sa.String(length=64), nullable=True),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ibge_code", "kind", name="uq_economic_analysis_municipality_kind"),
    )
    op.create_index("ix_economic_analyses_ibge_code", "economic_analyses", ["ibge_code"])


def downgrade() -> None:
    op.drop_index("ix_economic_analyses_ibge_code", table_name="economic_analyses")
    op.drop_table("economic_analyses")
    op.drop_table("benchmark_runs")
