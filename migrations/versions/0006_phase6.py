"""0006_phase6 — tabela de índices compostos calculados (Fase 6).

- ``score_results``: um registro por (município, índice), com metodologia
  versionada, região de referência, cobertura, score 0–100 (null quando não
  calculado), componentes com pesos/normalização/contribuição e limitações.
  Upsert por (município, índice): recalcular substitui o resultado anterior.

Revision ID: 0006_phase6
Revises: 0005_phase5
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_phase6"
down_revision = "0005_phase5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "score_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ibge_code", sa.String(length=7), nullable=False),
        sa.Column("index_id", sa.String(length=64), nullable=False),
        sa.Column("methodology_version", sa.String(length=32), nullable=False),
        sa.Column("reference_region", sa.String(length=64), nullable=False),
        sa.Column("reference_period", sa.String(length=64), nullable=True),
        sa.Column("coverage", sa.Float(), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("components", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ibge_code", "index_id", name="uq_score_result_municipality_index"),
    )
    op.create_index("ix_score_results_ibge_code", "score_results", ["ibge_code"])
    op.create_index("ix_score_results_index_id", "score_results", ["index_id"])


def downgrade() -> None:
    op.drop_index("ix_score_results_index_id", table_name="score_results")
    op.drop_index("ix_score_results_ibge_code", table_name="score_results")
    op.drop_table("score_results")
