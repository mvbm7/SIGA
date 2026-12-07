"""adiciona estoque patrimonial

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-07 10:17:15.776110

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('estoque_deposito',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('nome', sa.String(length=160), nullable=False),
    sa.Column('nome_chave', sa.String(), nullable=False),
    sa.Column('localizacao', sa.String(length=160), nullable=True),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('uq_estoque_deposito_nome', 'estoque_deposito', ['nome_chave'], unique=True)
    op.create_table('estoque_grupo',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('deposito_id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=160), nullable=False),
    sa.Column('nome_chave', sa.String(), nullable=False),
    sa.Column('minimo', sa.Integer(), nullable=False),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.CheckConstraint('minimo >= 0', name='ck_estoque_grupo_minimo'),
    sa.ForeignKeyConstraint(['deposito_id'], ['estoque_deposito.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('uq_estoque_grupo_nome', 'estoque_grupo', ['deposito_id', 'nome_chave'], unique=True)
    op.create_table('estoque_registro',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('tipo', sa.String(length=12), nullable=False),
    sa.Column('estado', sa.String(length=12), nullable=False),
    sa.Column('autor_id', sa.Integer(), nullable=False),
    sa.Column('dados', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint("estado IN ('PENDENTE', 'CONFIRMADO', 'APROVADO', 'REJEITADO', 'CANCELADO', 'TRATADO')", name='ck_estoque_registro_estado'),
    sa.CheckConstraint("tipo IN ('ENTRADA', 'SAIDA', 'RESERVA', 'CONFERENCIA')", name='ck_estoque_registro_tipo'),
    sa.ForeignKeyConstraint(['autor_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_estoque_registro_tipo_estado', 'estoque_registro', ['tipo', 'estado'], unique=False)
    op.create_table('estoque_evento',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('autor_id', sa.Integer(), nullable=False),
    sa.Column('chave', sa.String(length=36), nullable=False),
    sa.Column('acao', sa.String(length=30), nullable=False),
    sa.Column('assinatura', sa.String(length=64), nullable=False),
    sa.Column('registro_id', sa.Integer(), nullable=True),
    sa.Column('compensa_id', sa.Integer(), nullable=True),
    sa.Column('recurso_id', sa.Integer(), nullable=True),
    sa.Column('antes', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    sa.Column('depois', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('justificativa', sa.String(), nullable=True),
    sa.Column('ocorrido_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['autor_id'], ['usuario.id'], ),
    sa.ForeignKeyConstraint(['compensa_id'], ['estoque_evento.id'], ),
    sa.ForeignKeyConstraint(['registro_id'], ['estoque_registro.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('autor_id', 'chave', name='uq_estoque_evento_idempotencia'),
    sa.UniqueConstraint('compensa_id', name='uq_estoque_evento_compensacao')
    )
    op.create_index(op.f('ix_estoque_evento_registro_id'), 'estoque_evento', ['registro_id'], unique=False)
    op.create_table('estoque_bem',
    sa.Column('bem_id', sa.Integer(), nullable=False),
    sa.Column('grupo_id', sa.Integer(), nullable=False),
    sa.Column('disponivel', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['bem_id'], ['bem.id'], ),
    sa.ForeignKeyConstraint(['grupo_id'], ['estoque_grupo.id'], ),
    sa.PrimaryKeyConstraint('bem_id')
    )
    op.create_index(op.f('ix_estoque_bem_grupo_id'), 'estoque_bem', ['grupo_id'], unique=False)
    op.create_table('estoque_reserva_aprovada',
    sa.Column('bem_id', sa.Integer(), nullable=False),
    sa.Column('registro_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['bem_id'], ['estoque_bem.bem_id'], ),
    sa.ForeignKeyConstraint(['registro_id'], ['estoque_registro.id'], ),
    sa.PrimaryKeyConstraint('bem_id')
    )
    op.create_index(op.f('ix_estoque_reserva_aprovada_registro_id'), 'estoque_reserva_aprovada', ['registro_id'], unique=False)
    op.execute("""
        CREATE FUNCTION proteger_historico_estoque() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Histórico de estoque é imutável';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER proteger_historico_estoque
        BEFORE UPDATE OR DELETE ON estoque_evento
        FOR EACH ROW EXECUTE FUNCTION proteger_historico_estoque()
    """)
    op.execute("""
        CREATE TRIGGER impedir_truncamento_estoque
        BEFORE TRUNCATE ON estoque_evento
        FOR EACH STATEMENT EXECUTE FUNCTION proteger_historico_estoque()
    """)

    op.execute("""
        CREATE FUNCTION proteger_registro_estoque() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' AND NEW.id = OLD.id AND NEW.tipo = OLD.tipo
                AND NEW.autor_id = OLD.autor_id AND NEW.dados = OLD.dados
                AND ((OLD.estado = 'PENDENTE' AND (
                    (OLD.tipo IN ('ENTRADA', 'SAIDA') AND NEW.estado IN ('CONFIRMADO', 'CANCELADO')) OR
                    (OLD.tipo = 'RESERVA' AND NEW.estado IN ('APROVADO', 'CANCELADO', 'REJEITADO')) OR
                    (OLD.tipo = 'CONFERENCIA' AND NEW.estado = 'TRATADO')
                )) OR (OLD.tipo = 'RESERVA' AND OLD.estado = 'APROVADO' AND NEW.estado = 'CANCELADO')) THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Registro de estoque protegido';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER proteger_registro_estoque
        BEFORE UPDATE OR DELETE ON estoque_registro
        FOR EACH ROW EXECUTE FUNCTION proteger_registro_estoque()
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_estoque_reserva_aprovada_registro_id'), table_name='estoque_reserva_aprovada')
    op.drop_table('estoque_reserva_aprovada')
    op.drop_index(op.f('ix_estoque_bem_grupo_id'), table_name='estoque_bem')
    op.drop_table('estoque_bem')
    op.drop_index(op.f('ix_estoque_evento_registro_id'), table_name='estoque_evento')
    op.drop_table('estoque_evento')
    op.drop_index('ix_estoque_registro_tipo_estado', table_name='estoque_registro')
    op.drop_table('estoque_registro')
    op.drop_index('uq_estoque_grupo_nome', table_name='estoque_grupo')
    op.drop_table('estoque_grupo')
    op.drop_index('uq_estoque_deposito_nome', table_name='estoque_deposito')
    op.drop_table('estoque_deposito')
    op.execute('DROP FUNCTION proteger_historico_estoque()')
    op.execute('DROP FUNCTION proteger_registro_estoque()')
