"""Amplia o limite de upload e armazena novas planilhas em partes.

Revision ID: 0017
Revises: 0016
"""
import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("planilha_processo_tamanho_check", "planilha_processo", type_="check")
    op.create_check_constraint("ck_planilha_processo_tamanho", "planilha_processo",
                               "tamanho > 0 AND tamanho <= 524288000")
    op.alter_column("planilha_processo", "conteudo", existing_type=sa.LargeBinary(), nullable=True)
    op.create_table(
        "planilha_processo_parte",
        sa.Column("planilha_id", sa.Integer(), sa.ForeignKey("planilha_processo.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("ordem", sa.Integer(), primary_key=True),
        sa.Column("conteudo", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("ordem >= 0", name="ck_planilha_processo_parte_ordem"),
        sa.CheckConstraint("octet_length(conteudo) BETWEEN 1 AND 1048576", name="ck_planilha_processo_parte_tamanho"),
    )


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM planilha_processo WHERE tamanho > 2097152) THEN
                RAISE EXCEPTION 'A versão anterior não comporta planilhas maiores que 2 MB';
            END IF;
        END $$;
    """)
    op.execute("""
        UPDATE planilha_processo AS planilha
           SET conteudo = partes.conteudo
          FROM (SELECT planilha_id, string_agg(conteudo, ''::bytea ORDER BY ordem) AS conteudo
                  FROM planilha_processo_parte GROUP BY planilha_id) AS partes
         WHERE planilha.id = partes.planilha_id
    """)
    op.alter_column("planilha_processo", "conteudo", existing_type=sa.LargeBinary(), nullable=False)
    op.drop_constraint("ck_planilha_processo_tamanho", "planilha_processo", type_="check")
    op.create_check_constraint("planilha_processo_tamanho_check", "planilha_processo",
                               "tamanho > 0 AND tamanho <= 2097152")
    op.drop_table("planilha_processo_parte")
