"""Run from backend/. Only an explicit Alembic command opens the database."""
from alembic import context

from app.core.config import Settings
from app.database.connection import metadata_engine
from app.models.metadata import Base


def run_migrations() -> None:
    url = Settings().database_url
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = metadata_engine(url)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection, target_metadata=Base.metadata, render_as_batch=True
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
