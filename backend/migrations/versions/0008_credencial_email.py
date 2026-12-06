"""Adiciona e-mail único e preserva os identificadores legados."""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("usuario", sa.Column("email", sa.String(254)))
    op.create_unique_constraint("usuario_email_key", "usuario", ["email"])
    op.alter_column("usuario", "login", existing_type=sa.String(80), nullable=True)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM usuario WHERE login IS NULL OR email IS NOT NULL) THEN
                RAISE EXCEPTION 'A reversão removeria credenciais de e-mail cadastradas';
            END IF;
        END $$;
    """)
    op.alter_column("usuario", "login", existing_type=sa.String(80), nullable=False)
    op.drop_constraint("usuario_email_key", "usuario", type_="unique")
    op.drop_column("usuario", "email")
