"""Vincula setores a prédios e torna seus nomes únicos por prédio."""
import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("setor", sa.Column("predio_id", sa.Integer()))
    op.create_foreign_key("fk_setor_predio", "setor", "predio", ["predio_id"], ["id"])
    op.drop_constraint("setor_nome_key", "setor", type_="unique")
    op.execute("""
        WITH locations AS (
            SELECT setor_id, min(predio_id) AS predio_id
            FROM bem
            WHERE setor_id IS NOT NULL
            GROUP BY setor_id
            HAVING count(DISTINCT predio_id) = 1 AND count(predio_id) = count(*)
        ), choices AS (
            SELECT locations.*, count(*) OVER (PARTITION BY locations.predio_id, lower(btrim(setor.nome))) AS matches
            FROM locations JOIN setor ON setor.id = locations.setor_id
        )
        UPDATE setor SET predio_id = choices.predio_id
        FROM choices WHERE setor.id = choices.setor_id AND choices.matches = 1
    """)
    op.create_index("ix_setor_predio_id", "setor", ["predio_id"])
    op.create_index("uq_setor_predio_nome", "setor", ["predio_id", sa.text("lower(btrim(nome))")], unique=True)


def downgrade():
    raise RuntimeError("A reversão removeria os vínculos entre setores e prédios.")
