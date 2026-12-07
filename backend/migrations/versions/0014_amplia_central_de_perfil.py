"""amplia central de perfil

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-07 18:03:14.286326

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0014'
down_revision: Union[str, Sequence[str], None] = '0013'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('conta_desafio',
    sa.Column('chave', sa.String(length=64), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('expira_em', sa.DateTime(timezone=True), nullable=False),
    sa.Column('tentativas', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('chave')
    )
    op.create_index(op.f('ix_conta_desafio_expira_em'), 'conta_desafio', ['expira_em'], unique=False)
    op.create_index(op.f('ix_conta_desafio_usuario_id'), 'conta_desafio', ['usuario_id'], unique=False)
    op.create_table('conta_evento',
    sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('acao', sa.String(length=32), nullable=False),
    sa.Column('dispositivo', sa.String(length=90), nullable=True),
    sa.Column('ocorrido_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_conta_evento_ocorrido_em'), 'conta_evento', ['ocorrido_em'], unique=False)
    op.create_index('ix_conta_evento_usuario_data', 'conta_evento', ['usuario_id', 'ocorrido_em'], unique=False)
    op.create_table('conta_fator',
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('segredo', sa.LargeBinary(), nullable=False),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('expira_em', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ultimo_passo', sa.Integer(), nullable=True),
    sa.Column('recuperacao', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('usuario_id')
    )
    op.add_column('sessao', sa.Column('identificador', sa.String(length=36), server_default=sa.text('gen_random_uuid()::text'), nullable=False))
    op.add_column('sessao', sa.Column('iniciada_em', sa.DateTime(timezone=True), nullable=True))
    op.add_column('sessao', sa.Column('atividade_em', sa.DateTime(timezone=True), nullable=True))
    op.add_column('sessao', sa.Column('dispositivo', sa.String(length=90), nullable=True))
    op.create_unique_constraint('uq_sessao_identificador', 'sessao', ['identificador'])
    op.add_column('usuario', sa.Column('nome_exibicao', sa.String(length=160), nullable=True))
    op.add_column('usuario', sa.Column('avatar_chave', sa.String(length=48), nullable=True))
    op.add_column('usuario', sa.Column('avatar_imagem', sa.LargeBinary(), nullable=True))
    op.add_column('usuario', sa.Column('preferencias', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False))
    op.add_column('usuario', sa.Column('preferencias_versao', sa.Integer(), server_default=sa.text('0'), nullable=False))
    op.create_unique_constraint('uq_usuario_avatar_chave', 'usuario', ['avatar_chave'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('uq_usuario_avatar_chave', 'usuario', type_='unique')
    op.drop_column('usuario', 'preferencias_versao')
    op.drop_column('usuario', 'preferencias')
    op.drop_column('usuario', 'avatar_imagem')
    op.drop_column('usuario', 'avatar_chave')
    op.drop_column('usuario', 'nome_exibicao')
    op.drop_constraint('uq_sessao_identificador', 'sessao', type_='unique')
    op.drop_column('sessao', 'dispositivo')
    op.drop_column('sessao', 'atividade_em')
    op.drop_column('sessao', 'iniciada_em')
    op.drop_column('sessao', 'identificador')
    op.drop_table('conta_fator')
    op.drop_index('ix_conta_evento_usuario_data', table_name='conta_evento')
    op.drop_index(op.f('ix_conta_evento_ocorrido_em'), table_name='conta_evento')
    op.drop_table('conta_evento')
    op.drop_index(op.f('ix_conta_desafio_usuario_id'), table_name='conta_desafio')
    op.drop_index(op.f('ix_conta_desafio_expira_em'), table_name='conta_desafio')
    op.drop_table('conta_desafio')
