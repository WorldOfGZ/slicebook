"""SQLite engine, sessions and schema migrations."""

from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from slicebook.core.config import get_settings

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def _set_pragmas(connection: Any, _record: object) -> None:
    cursor = connection.cursor()
    # WAL lets readers continue during a write. It needs a local disk: docs/adr/0003.
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


def build_engine(url: str) -> Engine:
    """Create an engine whose every connection has the project's SQLite settings."""
    engine = create_engine(url)
    event.listen(engine, "connect", _set_pragmas)
    return engine


@lru_cache
def get_engine() -> Engine:
    """Return the process-wide engine."""
    return build_engine(get_settings().database_url)


def open_database() -> Session:
    """A session on the database, rolled back unless committed. Use it with ``with``."""
    return sessionmaker(get_engine(), expire_on_commit=False)()


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with open_database() as session:
        yield session


def alembic_config() -> Config:
    """Alembic configuration for the bundled migrations."""
    config = Config()
    config.set_main_option("script_location", MIGRATIONS_DIR.as_posix())
    return config


def upgrade_database() -> None:
    """Bring the schema to the latest version. Runs at every startup."""
    get_settings().data_dir.mkdir(parents=True, exist_ok=True)
    command.upgrade(alembic_config(), "head")
