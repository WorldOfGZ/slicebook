"""Files say what was done by hand on their objects, and where a print stops (docs/adr/0053).

The sliced files and the projects of a slicer that are there are read again.

Revision: 0041
Previous: 0040
"""

import sqlalchemy as sa
from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None

_FILES = sa.table("files", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))
_VERSIONS = sa.table(
    "file_versions", sa.column("file_id", sa.Uuid()), sa.column("analysis", sa.String())
)
_WAITING = sa.table(
    "waiting_files", sa.column("name", sa.String()), sa.column("analysis", sa.String())
)
_SLICED = (".3mf", ".gcode", ".gco", ".bgcode")


def _is_sliced(name: sa.ColumnElement[str]) -> sa.ColumnElement[bool]:
    return sa.or_(*(sa.func.lower(name).like(f"%{end}") for end in _SLICED))


def upgrade() -> None:
    # In the background, as in 0033. What was read before is shown until then.
    sliced = sa.select(_FILES.c.id).where(_is_sliced(_FILES.c.name))
    for table, chosen in (
        (_VERSIONS, _VERSIONS.c.file_id.in_(sliced)),
        (_WAITING, _is_sliced(_WAITING.c.name)),
    ):
        done = table.update().where(chosen, table.c.analysis == "done")
        op.execute(done.values(analysis="pending"))


def downgrade() -> None:
    """Nothing to undo: an older version leaves aside what it does not know."""
