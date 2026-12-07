"""Registra exclusão lógica de conversas.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ia_conversa", sa.Column("excluida_em", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("ia_conversa", "excluida_em")
