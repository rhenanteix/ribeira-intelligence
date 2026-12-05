"""0004_phase4 — tabelas de insights e oportunidades geradas (Fase 4).

- ``insights``: insights de regras determinísticas, com chave natural
  (município, regra, indicador, período) + versão; status
  active | superseded | expired (histórico preservado).
- ``opportunities``: oportunidades territoriais, chave natural
  (município, regra) + versão, mesmo padrão de versionamento.

Revision ID: 0004_phase4
Revises: 0003_phase3
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_phase4"
down_revision = "0003_phase3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "insights",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ibge_code", sa.String(length=7), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("indicator_id", sa.String(length=128), nullable=False),
        sa.Column("reference_period", sa.String(length=64), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "ibge_code",
            "rule_id",
            "indicator_id",
            "reference_period",
            "version",
            name="uq_insight_municipality_rule_indicator_period_version",
        ),
    )
    op.create_table(
        "opportunities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ibge_code", sa.String(length=7), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("related_indicators", sa.JSON(), nullable=False),
        sa.Column("potentially_benefited_entities", sa.JSON(), nullable=False),
        sa.Column("recommendations", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("criteria_used", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "ibge_code", "rule_id", "version", name="uq_opportunity_municipality_rule_version"
        ),
    )
    for table in ("insights", "opportunities"):
        op.create_index(f"ix_{table}_ibge_code", table, ["ibge_code"])
        op.create_index(f"ix_{table}_rule_id", table, ["rule_id"])
        op.create_index(f"ix_{table}_status", table, ["status"])
    op.create_index("ix_insights_category", "insights", ["category"])
    op.create_index("ix_insights_type", "insights", ["type"])
    op.create_index("ix_opportunities_category", "opportunities", ["category"])


def downgrade() -> None:
    for table in ("insights", "opportunities"):
        op.drop_index(f"ix_{table}_ibge_code", table_name=table)
        op.drop_index(f"ix_{table}_rule_id", table_name=table)
        op.drop_index(f"ix_{table}_status", table_name=table)
    op.drop_index("ix_insights_category", table_name="insights")
    op.drop_index("ix_insights_type", table_name="insights")
    op.drop_index("ix_opportunities_category", table_name="opportunities")
    op.drop_table("opportunities")
    op.drop_table("insights")
