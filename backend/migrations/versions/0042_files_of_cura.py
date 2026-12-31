"""The files of Cura say how they were sliced (docs/adr/0054).

Those that are there are read again, and the ".ufp" for the first time.

Revision: 0042
Previous: 0041
"""

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None

_FILES = sa.table("files", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))


def _table(name: str, owner: sa.ColumnClause[Any]) -> sa.TableClause:
    read = sa.column("analysis", sa.String()), sa.column("details", sa.JSON(none_as_null=True))
    return sa.table(name, owner, *read)


_VERSIONS = _table("file_versions", sa.column("file_id", sa.Uuid()))
_WAITING = _table("waiting_files", sa.column("name", sa.String()))

type Condition = sa.ColumnElement[bool]


def _named(table: sa.TableClause, *ends: str) -> Condition:
    names = _FILES if table is _VERSIONS else table
    named = sa.or_(*(sa.func.lower(names.c.name).like(f"%{end}") for end in ends))
    if table is _VERSIONS:
        return table.c.file_id.in_(sa.select(_FILES.c.id).where(named))
    return named


def _of_cura(table: sa.TableClause) -> Condition:
    """It says its name, except in a project, where nothing found it until now."""
    slicer = sa.func.json_extract(table.c.details, "$.slicer")
    unknown = sa.and_(_named(table, ".3mf"), slicer.is_(None))
    return sa.or_(slicer.like("%Cura%"), unknown)


def upgrade() -> None:
    # In the background, as in 0041. What was read before is shown until then.
    for table in (_VERSIONS, _WAITING):
        new = sa.and_(_named(table, ".ufp"), table.c.analysis == "none")
        known = sa.and_(_of_cura(table), table.c.analysis == "done")
        op.execute(table.update().where(sa.or_(new, known)).values(analysis="pending"))


def downgrade() -> None:
    # An older version does not read a ".ufp", nor supports of a kind that nobody knows.
    for table in (_VERSIONS, _WAITING):
        ours = _named(table, ".ufp")
        op.execute(table.update().where(ours).values(analysis="none", details=None))
        read = sa.and_(_of_cura(table), table.c.analysis == "done")
        op.execute(table.update().where(read).values(analysis="pending", details=None))
