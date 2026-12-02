from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.autogenerate import compare_metadata
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.connection import metadata_engine
from app.models.metadata import Base, Dataset


def test_initial_migration_matches_models(tmp_path, monkeypatch):
    """Exercise a disposable SQLite file only when manually invoked."""
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    engine = metadata_engine(url)
    try:
        with engine.connect() as conn:
            assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        with Session(engine) as session:
            session.add(Dataset(owner_id="missing-user", name="orphan"))
            with pytest.raises(IntegrityError):
                session.commit()

        command.downgrade(config, "base")
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    finally:
        engine.dispose()
