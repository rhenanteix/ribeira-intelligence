"""0005_phase5 — tabelas de análises educacionais e ambientais (Fase 5).

- ``education_analyses``: overview/institutions/courses/opportunities/skills_gap
  por município. Sem indicador educacional no catálogo, o resultado guarda a
  cobertura (0) e as lacunas documentadas — nunca valores inventados.
- ``environmental_analyses``: overview/land_use/protected_areas/water/
  sustainability por município. O overview guarda o contexto territorial real
  (geometria/área/vizinhos); as demais, cobertura e lacunas.

Revision ID: 0005_phase5
Revises: 0004_phase4
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_phase5"
down_revision = "0004_phase4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    table_constraints = {
        "education_analyses": "uq_education_analysis_municipality_kind",
        "environmental_analyses": "uq_environmental_analysis_municipality_kind",
    }
    for table in ("education_analyses", "environmental_analyses"):
        op.create_table(
            table,
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("ibge_code", sa.String(length=7), nullable=False),
            sa.Column("kind", sa.String(length=64), nullable=False),
            sa.Column("reference_period", sa.String(length=64), nullable=True),
            sa.Column("methodology", sa.Text(), nullable=True),
            sa.Column("result", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("ibge_code", "kind", name=table_constraints[table]),
        )
        op.create_index(f"ix_{table}_ibge_code", table, ["ibge_code"])


def downgrade() -> None:
    for table in ("education_analyses", "environmental_analyses"):
        op.drop_index(f"ix_{table}_ibge_code", table_name=table)
        op.drop_table(table)
