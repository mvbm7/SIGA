from alembic import context
from siga.config import engine
from siga.models import Base
from siga import audit, conquests_models, duplicates, intelligence_models, spreadsheets, stock_models  # registra as tabelas dos módulos

if context.is_offline_mode():
    context.configure(url=engine.url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
