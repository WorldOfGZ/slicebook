"""SQLite engine, sessions and schema migrations."""

from collections.abc import Iterator
from contextlib import suppress
from functools import lru_cache
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from slicebook.core import backups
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
    # Its errors go to the logs, where the names of people and files have nothing to do.
    engine = create_engine(url, hide_parameters=True)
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
    """Bring the schema to the latest version, after a copy. Runs at every startup."""
    settings = get_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    revision = _revision(settings.database_path)
    if revision and revision != ScriptDirectory.from_config(alembic_config()).get_current_head():
        backups.make(settings.database_path, settings.backups_dir, revision)
    _keep_private(settings.database_path)
    command.upgrade(alembic_config(), "head")


def _keep_private(database: Path) -> None:
    """Only for the application: it holds the accounts. SQLite gives its other files the same."""
    # Some disks know nothing of permissions.
    with suppress(OSError):
        database.touch(mode=0o600)
        for path in database.parent.glob(f"{database.name}*"):
            path.chmod(0o600)


def _revision(database: Path) -> str | None:
    """The version of the schema on the disk, or nothing before the first start."""
    if not database.exists():
        return None
    with get_engine().connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()
