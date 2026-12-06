"""Registra reaberturas e aprovações de resultados de auditoria."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evento_sessao_auditoria",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("sessao_id", sa.Integer, sa.ForeignKey("sessao_auditoria.id"), nullable=False),
        sa.Column("autor_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("encerramento_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ocorrido_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acao", sa.String(10), nullable=False),
        sa.Column("resultado", JSONB),
        sa.UniqueConstraint("sessao_id", "encerramento_em", "acao"),
        sa.CheckConstraint("acao IN ('REABERTURA', 'APROVACAO')"),
        sa.CheckConstraint("(acao = 'APROVACAO') = (resultado IS NOT NULL)"),
    )


def downgrade():
    op.drop_table("evento_sessao_auditoria")
