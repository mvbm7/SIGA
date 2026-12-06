"""Autoria e data de criação de contas cadastradas pelo SIGA."""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("usuario", sa.Column("criado_por_id", sa.Integer()))
    op.add_column("usuario", sa.Column("criado_em", sa.DateTime(timezone=True)))
    op.create_foreign_key("fk_usuario_criado_por", "usuario", "usuario", ["criado_por_id"], ["id"])
    op.alter_column("usuario", "criado_em", server_default=sa.func.now())


def downgrade():
    op.drop_constraint("fk_usuario_criado_por", "usuario", type_="foreignkey")
    op.drop_column("usuario", "criado_em")
    op.drop_column("usuario", "criado_por_id")
