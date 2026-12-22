"""Alembic environment: the database URL and the models come from the application."""

from typing import Any

from alembic import context
from sqlalchemy import Connection

from slicebook.core.config import get_settings
from slicebook.core.database import build_engine
from slicebook.models import Base


def begin(connection: Connection) -> None:
    """Prepare a connection that can rebuild tables without losing what refers to them.

    To change a table, SQLite needs a new one, and the old one is dropped. With foreign keys on,
    that also deletes every row that refers to it: the files of all projects, for example. SQLite
    only lets them be turned off outside a transaction. A single transaction then holds
    everything, so that a migration that fails leaves the database as it was.
    """
    driver: Any = connection.connection.driver_connection
    # Otherwise the driver commits by itself around the changes of the schema.
    driver.isolation_level = None
    driver.execute("PRAGMA foreign_keys=OFF")
    connection.exec_driver_sql("BEGIN IMMEDIATE")


def migrate(connection: Connection) -> None:
    begin(connection)
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        # SQLite cannot alter a column in place: Alembic rebuilds the table.
        render_as_batch=True,
        transactional_ddl=True,
    )
    with context.begin_transaction():
        context.run_migrations()
    if lost := connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
        tables = sorted({row[0] for row in lost})
        raise RuntimeError(f"rows that refer to nothing after the migration: {tables}")
    connection.commit()


def run_migrations() -> None:
    engine = build_engine(get_settings().database_url)
    try:
        with engine.connect() as connection:
            migrate(connection)
    finally:
        engine.dispose()


run_migrations()
