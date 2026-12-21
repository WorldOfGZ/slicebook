"""Alembic environment: the database URL and the models come from the application."""

from alembic import context

from slicebook.core.config import get_settings
from slicebook.core.database import build_engine
from slicebook.models import Base


def run_migrations() -> None:
    engine = build_engine(get_settings().database_url)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            # SQLite cannot alter a column in place: Alembic rebuilds the table.
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations()
