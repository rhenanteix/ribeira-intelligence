"""0003_phase3 — tabelas de análises processadas da Fase 3.

- ``tourism_analyses``: análises turísticas processadas por município/kind.
- ``business_analyses``: análises empresariais processadas por município/kind.

Revision ID: 0003_phase3
Revises: 0002_phase2
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_phase3"
down_revision = "0002_phase2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tourism_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ibge_code", sa.String(length=7), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("reference_period", sa.String(length=64), nullable=True),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ibge_code", "kind", name="uq_tourism_analysis_municipality_kind"),
    )
    op.create_table(
        "business_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ibge_code", sa.String(length=7), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("reference_period", sa.String(length=64), nullable=True),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ibge_code", "kind", name="uq_business_analysis_municipality_kind"),
    )
    op.create_index("ix_tourism_analyses_ibge_code", "tourism_analyses", ["ibge_code"])
    op.create_index("ix_business_analyses_ibge_code", "business_analyses", ["ibge_code"])


def downgrade() -> None:
    op.drop_index("ix_business_analyses_ibge_code", table_name="business_analyses")
    op.drop_index("ix_tourism_analyses_ibge_code", table_name="tourism_analyses")
    op.drop_table("business_analyses")
    op.drop_table("tourism_analyses")
