"""Protege o histórico e exige um evento para cada revisão."""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE FUNCTION siga_historico_imutavel() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'O histórico cadastral só admite acréscimos';
        END;
        $$;
        CREATE TRIGGER historico_bem_imutavel
            BEFORE UPDATE OR DELETE OR TRUNCATE ON historico_bem
            FOR EACH STATEMENT EXECUTE FUNCTION siga_historico_imutavel();
    """)
    op.execute("""
        CREATE FUNCTION siga_bem_exige_historico() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF (TG_OP = 'INSERT' AND NEW.versao <> 1)
                OR (TG_OP = 'UPDATE' AND NEW.versao <> OLD.versao + 1) THEN
                RAISE EXCEPTION 'Versão cadastral inválida';
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM historico_bem WHERE bem_id = NEW.id AND versao = NEW.versao
            ) THEN
                RAISE EXCEPTION 'Revisão cadastral sem histórico';
            END IF;
            RETURN NULL;
        END;
        $$;
        CREATE CONSTRAINT TRIGGER bem_exige_historico
            AFTER INSERT OR UPDATE ON bem
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW EXECUTE FUNCTION siga_bem_exige_historico();
    """)


def downgrade():
    op.execute("DROP TRIGGER bem_exige_historico ON bem")
    op.execute("DROP FUNCTION siga_bem_exige_historico()")
    op.execute("DROP TRIGGER historico_bem_imutavel ON historico_bem")
    op.execute("DROP FUNCTION siga_historico_imutavel()")
