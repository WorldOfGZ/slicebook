"""Each spool of a print says which integration knows it.

Revision: 0011
Previous: 0010
"""

from collections.abc import Callable
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

_PRINTS = sa.table("prints", sa.column("id", sa.Uuid()), sa.column("spools", sa.JSON()))


def _each(change: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
    connection = op.get_bind()
    for entry in connection.execute(sa.select(_PRINTS)).all():
        if entry.spools:
            spools = [change(used) for used in entry.spools]
            connection.execute(
                _PRINTS.update().where(_PRINTS.c.id == entry.id).values(spools=spools)
            )


def upgrade() -> None:
    # Until now there was a single one. A spool that was imported has no number, and no source.
    _each(lambda used: {**used, "source": "spoolman" if used["id"] else ""})


def downgrade() -> None:
    _each(lambda used: {name: value for name, value in used.items() if name != "source"})
