"""Registra a criação da conta inicial de produção.

Revision ID: 0018
Revises: 0017
"""
import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "implantacao_inicial",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("concluida_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ck_implantacao_inicial_unica"),
    )


def downgrade():
    op.drop_table("implantacao_inicial")
