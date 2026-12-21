"""Database settings and migrations."""

from alembic import command
from sqlalchemy import inspect, text

from slicebook.core.database import alembic_config, get_engine, upgrade_database


def test_migrations_match_the_models() -> None:
    """A model change without its migration makes this fail."""
    upgrade_database()
    command.check(alembic_config())


def test_migrations_can_be_undone_and_replayed() -> None:
    """Every migration has a working downgrade, and running twice changes nothing."""
    upgrade_database()
    command.downgrade(alembic_config(), "base")
    assert inspect(get_engine()).get_table_names() == ["alembic_version"]
    upgrade_database()
    upgrade_database()
    assert "settings" in inspect(get_engine()).get_table_names()


def test_connections_use_the_expected_sqlite_settings() -> None:
    """WAL for concurrent reads, and foreign keys, which SQLite ignores by default."""
    upgrade_database()
    with get_engine().connect() as connection:
        assert connection.scalar(text("PRAGMA journal_mode")) == "wal"
        assert connection.scalar(text("PRAGMA foreign_keys")) == 1
