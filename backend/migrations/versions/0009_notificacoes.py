"""Registra notificações e leitura por destinatário."""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "notificacao",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("destinatario_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("chave", sa.String(100), nullable=False),
        sa.Column("titulo", sa.String(160), nullable=False),
        sa.Column("mensagem", sa.String(), nullable=False),
        sa.Column("referencia_id", sa.Integer, nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("lida_em", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("destinatario_id", "chave"),
    )
    op.create_index("ix_notificacao_destinatario_id", "notificacao", ["destinatario_id", "id"])
    op.create_index("ix_notificacao_nao_lida", "notificacao", ["destinatario_id"],
                    postgresql_where=sa.text("lida_em IS NULL"))


def downgrade():
    op.drop_table("notificacao")
