"""Armazena suspeitas em pares e trilha de revisão."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("suspeita_duplicidade",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("bem_a_id", sa.Integer, sa.ForeignKey("bem.id"), nullable=False),
        sa.Column("bem_b_id", sa.Integer, sa.ForeignKey("bem.id"), nullable=False),
        sa.Column("lote_id", sa.Integer, sa.ForeignKey("lote_importacao.id")),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("confianca", sa.String(5), nullable=False),
        sa.Column("criterio", sa.String(22), nullable=False),
        sa.Column("motivos", JSONB, nullable=False),
        sa.Column("assinatura", sa.String(64), nullable=False),
        sa.Column("identificada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("verificada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolvida_em", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("bem_a_id", "bem_b_id"),
        sa.CheckConstraint("bem_a_id < bem_b_id"),
        sa.CheckConstraint("status IN ('PENDENTE','CONFIRMADA','DISTINTOS','CORRIGIDA','SEM_EVIDENCIA')"),
        sa.CheckConstraint("confianca IN ('ALTA','MEDIA','BAIXA')"),
        sa.CheckConstraint("criterio IN ('SERIE_IGUAL','SERIE_PROXIMA','DADOS_COINCIDENTES')"),
    )
    op.create_index("ix_suspeita_status_data", "suspeita_duplicidade", ["status", "identificada_em", "id"])
    op.create_index("ix_suspeita_duplicidade_lote_id", "suspeita_duplicidade", ["lote_id"])
    op.create_index("ix_suspeita_bem_b", "suspeita_duplicidade", ["bem_b_id"])
    op.create_table("revisao_duplicidade",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("suspeita_id", sa.Integer, sa.ForeignKey("suspeita_duplicidade.id"), nullable=False),
        sa.Column("autor_id", sa.Integer, sa.ForeignKey("usuario.id")),
        sa.Column("ocorrido_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("acao", sa.String(16), nullable=False),
        sa.Column("justificativa", sa.String(), nullable=False),
        sa.Column("evidencia", JSONB, nullable=False),
    )
    op.create_index("ix_revisao_duplicidade_suspeita_id", "revisao_duplicidade", ["suspeita_id"])
    normalized_serial = "regexp_replace(translate(lower(numero_serie), " + (
        "'áàâãäéèêëíìîïóòôõöúùûüçñýÿ', 'aaaaaeeeeiiiiooooouuuucnyy'), '[^a-z0-9]', '', 'g')"
    )
    op.create_index("ix_bem_serie_duplicidade", "bem", [sa.text(normalized_serial), "id"])
    op.create_index("ix_bem_fabricante_modelo_duplicidade", "bem", [sa.text("lower(fabricante)"), sa.text("lower(modelo)"), "id"])
    op.create_index("ix_bem_aquisicao_categoria_duplicidade", "bem", ["data_aquisicao", "valor_aquisicao", "categoria_id"])


def downgrade():
    raise RuntimeError("A reversão removeria o histórico de suspeitas e revisões.")
