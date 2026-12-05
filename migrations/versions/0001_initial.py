"""0001_initial — tabelas próprias do Intelligence (analysis_runs, data_availability).

Revision ID: 0001_initial
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("ibge_codes", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "data_availability",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ibge_code", sa.String(length=7), nullable=False),
        sa.Column("indicator_code", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("reference_period", sa.String(length=64), nullable=True),
        sa.Column("source", sa.String(length=128), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ibge_code", "indicator_code", name="uq_availability_municipality_indicator"),
    )
    op.create_index("ix_data_availability_ibge_code", "data_availability", ["ibge_code"])
    op.create_index("ix_data_availability_indicator_code", "data_availability", ["indicator_code"])


def downgrade() -> None:
    op.drop_index("ix_data_availability_indicator_code", table_name="data_availability")
    op.drop_index("ix_data_availability_ibge_code", table_name="data_availability")
    op.drop_table("data_availability")
    op.drop_table("analysis_runs")
