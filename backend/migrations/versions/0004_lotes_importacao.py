"""Registro transacional de planilhas confirmadas."""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evento_conferencia",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("sessao_id", sa.Integer(), sa.ForeignKey("sessao_auditoria.id"), nullable=False),
        sa.Column("bem_id", sa.Integer(), sa.ForeignKey("bem.id"), nullable=False),
        sa.Column("conferente_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("ocorrido_em", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_evento_conferencia_ocorrido_em", "evento_conferencia", ["ocorrido_em"])
    op.execute("""
        INSERT INTO evento_conferencia (sessao_id, bem_id, conferente_id, ocorrido_em)
        SELECT sessao_id, bem_id, conferente_id, conferido_em
        FROM item_auditoria WHERE conferido_em IS NOT NULL
    """)
    op.create_table(
        "lote_importacao",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("autor_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("confirmado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("quantidade", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantidade > 0"),
    )
    op.create_index("ix_lote_importacao_confirmado_em", "lote_importacao", ["confirmado_em"])
    op.add_column("historico_bem", sa.Column("lote_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_historico_bem_lote", "historico_bem", "lote_importacao", ["lote_id"], ["id"])
    op.create_index("ix_historico_bem_lote_id", "historico_bem", ["lote_id"])


def downgrade():
    op.drop_table("evento_conferencia")
    op.drop_index("ix_historico_bem_lote_id", table_name="historico_bem")
    op.drop_constraint("fk_historico_bem_lote", "historico_bem", type_="foreignkey")
    op.drop_column("historico_bem", "lote_id")
    op.drop_table("lote_importacao")
