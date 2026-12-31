"""The movements of a binary G-code are read, and the objects of PrusaSlicer (docs/adr/0056).

The files that may have either are read again. The objects that failed in a print lose the quotes
that PrusaSlicer puts around their names for Klipper: they would not be those of the file any more.

Revision: 0044
Previous: 0043
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None

_FILES = sa.table("files", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))
_VERSIONS = sa.table(
    "file_versions", sa.column("file_id", sa.Uuid()), sa.column("analysis", sa.String())
)
_WAITING = sa.table(
    "waiting_files", sa.column("name", sa.String()), sa.column("analysis", sa.String())
)
_ENDS = (".bgcode", ".gcode", ".gco")
_PRINTS = sa.table("prints", sa.column("id", sa.Uuid()), sa.column("failed_pieces", sa.JSON()))
_ADDED = re.compile(r"_(?:3mf|amf|drc|obj|ply|step|stl|stp|svg)$", re.IGNORECASE)
_INSTANCE = re.compile(r"_\(Instance_\d+\)$")


def _without_quotes(piece: dict[str, str]) -> dict[str, str]:
    """As metadata/pieces.py reads them from now on."""
    label, name = piece["label"], piece["name"]
    if not (label.startswith("'") and label.endswith("'")):
        return piece
    bare = _ADDED.sub("", _INSTANCE.sub("", name.strip("'")))
    return {**piece, "label": label.strip("'"), "name": bare}


def _is_gcode(name: sa.ColumnElement[str]) -> sa.ColumnElement[bool]:
    return sa.or_(*(sa.func.lower(name).like(f"%{end}") for end in _ENDS))


def upgrade() -> None:
    # In the background, as in 0041. What was read before is shown until then.
    concerned = sa.select(_FILES.c.id).where(_is_gcode(_FILES.c.name))
    for table, chosen in (
        (_VERSIONS, _VERSIONS.c.file_id.in_(concerned)),
        (_WAITING, _is_gcode(_WAITING.c.name)),
    ):
        done = table.update().where(chosen, table.c.analysis == "done")
        op.execute(done.values(analysis="pending"))
    connection = op.get_bind()
    for one, failed in connection.execute(sa.select(_PRINTS.c.id, _PRINTS.c.failed_pieces)).all():
        if failed and (bare := [_without_quotes(piece) for piece in failed]) != failed:
            connection.execute(
                _PRINTS.update().where(_PRINTS.c.id == one).values(failed_pieces=bare)
            )


def downgrade() -> None:
    """Nothing to undo: an older version reads the same details."""
