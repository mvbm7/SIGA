"""fundacao de conquistas

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-06 23:03:52.360716

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('conquistas_participacao',
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('ativa', sa.Boolean(), nullable=False),
    sa.Column('ranking', sa.Boolean(), nullable=False),
    sa.Column('avisos', sa.Boolean(), nullable=False),
    sa.Column('desde', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('usuario_id')
    )
    op.create_table('evento_conquistas',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('autor_id', sa.Integer(), nullable=True),
    sa.Column('acao', sa.String(length=30), nullable=False),
    sa.Column('chave', sa.String(length=120), nullable=False),
    sa.Column('detalhes', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('ocorrido_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['autor_id'], ['usuario.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('chave')
    )
    op.create_index('ix_evento_conquistas_usuario_data', 'evento_conquistas', ['usuario_id', 'ocorrido_em'], unique=False)
    op.create_table('desafio_conquistas',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('autor_id', sa.Integer(), nullable=False),
    sa.Column('setor_id', sa.Integer(), nullable=True),
    sa.Column('titulo', sa.String(length=160), nullable=False),
    sa.Column('descricao', sa.String(), nullable=False),
    sa.Column('tipo', sa.String(length=24), nullable=False),
    sa.Column('coletivo', sa.Boolean(), nullable=False),
    sa.Column('objetivo', sa.Integer(), nullable=False),
    sa.Column('minimo', sa.Integer(), nullable=False),
    sa.Column('recompensa', sa.Integer(), nullable=False),
    sa.Column('participantes', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('inicio', sa.DateTime(timezone=True), nullable=False),
    sa.Column('fim', sa.DateTime(timezone=True), nullable=False),
    sa.Column('publicado_em', sa.DateTime(timezone=True), nullable=True),
    sa.Column('encerrado_em', sa.DateTime(timezone=True), nullable=True),
    sa.Column('estado', sa.String(length=12), nullable=False),
    sa.CheckConstraint("estado IN ('RASCUNHO','PUBLICADO','CANCELADO','ENCERRADO')"),
    sa.CheckConstraint('inicio < fim AND objetivo > 0 AND minimo > 0 AND recompensa >= 0'),
    sa.ForeignKeyConstraint(['autor_id'], ['usuario.id'], ),
    sa.ForeignKeyConstraint(['setor_id'], ['setor.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_desafio_tipo_periodo', 'desafio_conquistas', ['tipo', 'inicio', 'fim'], unique=False)
    op.create_table('contribuicao_xp',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('historico_id', sa.Integer(), nullable=False),
    sa.Column('bem_id', sa.Integer(), nullable=False),
    sa.Column('tipo', sa.String(length=24), nullable=False),
    sa.Column('pontos', sa.Integer(), nullable=False),
    sa.Column('regra', sa.String(length=80), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('ocorrido_em', sa.DateTime(timezone=True), nullable=False),
    sa.Column('validado_em', sa.DateTime(timezone=True), nullable=True),
    sa.Column('motivo', sa.String(), nullable=True),
    sa.CheckConstraint("status IN ('PENDENTE','VALIDADA','REJEITADA','INVALIDADA')"),
    sa.ForeignKeyConstraint(['bem_id'], ['bem.id'], ),
    sa.ForeignKeyConstraint(['historico_id'], ['historico_bem.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('bem_id', 'tipo'),
    sa.UniqueConstraint('historico_id')
    )
    op.create_index('ix_contribuicao_tipo_data', 'contribuicao_xp', ['tipo', 'ocorrido_em'], unique=False)
    op.create_index('ix_contribuicao_usuario_data', 'contribuicao_xp', ['usuario_id', 'ocorrido_em'], unique=False)
    op.create_table('lancamento_xp',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('contribuicao_id', sa.Integer(), nullable=True),
    sa.Column('desafio_id', sa.Integer(), nullable=True),
    sa.Column('responsavel_id', sa.Integer(), nullable=True),
    sa.Column('chave', sa.String(length=120), nullable=False),
    sa.Column('regra', sa.String(length=80), nullable=False),
    sa.Column('tipo', sa.String(length=24), nullable=False),
    sa.Column('xp', sa.Integer(), nullable=False),
    sa.Column('ocorrido_em', sa.DateTime(timezone=True), nullable=False),
    sa.Column('registrado_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('motivo', sa.String(), nullable=True),
    sa.CheckConstraint('(contribuicao_id IS NOT NULL) <> (desafio_id IS NOT NULL)'),
    sa.CheckConstraint('xp <> 0'),
    sa.ForeignKeyConstraint(['contribuicao_id'], ['contribuicao_xp.id'], ),
    sa.ForeignKeyConstraint(['desafio_id'], ['desafio_conquistas.id'], ),
    sa.ForeignKeyConstraint(['responsavel_id'], ['usuario.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('chave')
    )
    op.create_index('ix_lancamento_periodo', 'lancamento_xp', ['ocorrido_em'], unique=False)
    op.create_index('ix_lancamento_usuario_data', 'lancamento_xp', ['usuario_id', 'ocorrido_em'], unique=False)

    op.execute("""
        CREATE FUNCTION siga_lancamento_xp_imutavel() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'O livro-razão de XP só admite lançamentos novos';
        END;
        $$;
        CREATE TRIGGER lancamento_xp_imutavel
            BEFORE UPDATE OR DELETE OR TRUNCATE ON lancamento_xp
            FOR EACH STATEMENT EXECUTE FUNCTION siga_lancamento_xp_imutavel();
    """)


def downgrade() -> None:
    raise RuntimeError("A reversão removeria o livro-razão de XP.")
