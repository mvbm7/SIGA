"""Planilhas Excel associadas a processos."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "planilha_processo",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("processo", sa.String(160), nullable=False),
        sa.Column("arquivo", sa.String(160), nullable=False),
        sa.Column("autor_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("enviada_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tamanho", sa.Integer(), nullable=False),
        sa.Column("conteudo", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("tamanho > 0 AND tamanho <= 2097152"),
        sa.CheckConstraint("octet_length(conteudo) = tamanho"),
    )
    op.create_index("ix_planilha_processo_enviada_em", "planilha_processo", ["enviada_em"])


def downgrade():
    op.drop_table("planilha_processo")
