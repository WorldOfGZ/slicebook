"""The sliced files that are there are read again: most of their settings were left out.

Revision: 0023
Previous: 0022
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

_FILES = sa.table("files", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))
_VERSIONS = sa.table(
    "file_versions", sa.column("file_id", sa.Uuid()), sa.column("analysis", sa.String())
)
_SLICED = (".3mf", ".gcode", ".gco", ".bgcode")


def upgrade() -> None:
    # In the background, one at a time, once the application has started. What was read before stays
    # until then.
    name = sa.func.lower(_FILES.c.name)
    sliced = sa.select(_FILES.c.id).where(sa.or_(*(name.like(f"%{end}") for end in _SLICED)))
    done = _VERSIONS.update().where(_VERSIONS.c.file_id.in_(sliced), _VERSIONS.c.analysis == "done")
    op.execute(done.values(analysis="pending"))


def downgrade() -> None:
    """Nothing to undo: an older version does not look at the settings."""
