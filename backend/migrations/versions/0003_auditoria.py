"""Sessões e itens de auditoria patrimonial."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sessao_auditoria",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("titulo", sa.String(160), nullable=False),
        sa.Column("titular_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("aberta_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("encerrada_em", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('ABERTA','CONCLUIDA','INCOMPLETO')"),
        sa.CheckConstraint("(status = 'ABERTA') = (encerrada_em IS NULL)"),
    )
    op.create_table(
        "item_auditoria",
        sa.Column("sessao_id", sa.Integer(), sa.ForeignKey("sessao_auditoria.id"), primary_key=True),
        sa.Column("bem_id", sa.Integer(), sa.ForeignKey("bem.id"), primary_key=True),
        sa.Column("numero", sa.String(80), nullable=False),
        sa.Column("nome", sa.String(160), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("conferente_id", sa.Integer(), sa.ForeignKey("usuario.id")),
        sa.Column("conferido_em", sa.DateTime(timezone=True)),
        sa.Column("divergencia", sa.String()),
        sa.Column("observacao", sa.String()),
        sa.CheckConstraint("status IN ('PENDENTE','ENCONTRADO','NAO_ENCONTRADO','INCOMPLETO')"),
        sa.CheckConstraint("(status IN ('ENCONTRADO','NAO_ENCONTRADO')) = (conferente_id IS NOT NULL)"),
        sa.CheckConstraint("(conferente_id IS NULL) = (conferido_em IS NULL)"),
    )
    op.create_index("ix_historico_bem_ocorrido_em", "historico_bem", ["ocorrido_em", "id"])


def downgrade():
    op.drop_index("ix_historico_bem_ocorrido_em", table_name="historico_bem")
    op.drop_table("item_auditoria")
    op.drop_table("sessao_auditoria")
