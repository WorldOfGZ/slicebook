"""What a print used is no longer told to the manager of spools (docs/adr/0028).

Each spool of a print said what the other side was told, and whether that was sure. One that was
taken off a print stayed there, with no weight, until the other side knew.

Revision: 0019
Previous: 0018
"""

from collections.abc import Callable
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

type Values = dict[str, Any]

_PRINTS = sa.table("prints", sa.column("id", sa.Uuid()), sa.column("spools", sa.JSON()))
_TRASH = sa.table("trash", sa.column("id", sa.Uuid()), sa.column("content", sa.JSON()))
_TOLD = ("counted", "unsure")


def _each(change: Callable[[list[Values]], list[Values]]) -> None:
    connection = op.get_bind()
    for entry in connection.execute(sa.select(_PRINTS)).all():
        if entry.spools:
            connection.execute(
                _PRINTS.update().where(_PRINTS.c.id == entry.id).values(spools=change(entry.spools))
            )
    # What was deleted can come back.
    for entry in connection.execute(sa.select(_TRASH)).all():
        prints = (entry.content or {}).get("prints", [])
        if any(one.get("spools") for one in prints):
            changed = [{**one, "spools": change(one.get("spools") or [])} for one in prints]
            connection.execute(
                _TRASH.update()
                .where(_TRASH.c.id == entry.id)
                .values(content={**entry.content, "prints": changed})
            )


def upgrade() -> None:
    _each(
        lambda spools: [
            {name: value for name, value in used.items() if name not in _TOLD}
            for used in spools
            if used["grams"]
        ]
    )


def downgrade() -> None:
    # As if everything had been told: the version of before would send it otherwise.
    _each(lambda spools: [{**used, "counted": used["grams"], "unsure": False} for used in spools])
