"""CAD files that are already there are read as well: their preview, and what they say.

Revision: 0015
Previous: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

_CAD = ("sldprt", "sldasm", "slddrw", "fcstd")
_FILES = sa.table("files", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))
_VERSIONS = sa.table(
    "file_versions",
    sa.column("file_id", sa.Uuid()),
    sa.column("analysis", sa.String()),
    sa.column("details", sa.JSON(none_as_null=True)),
)


def _of_cad() -> sa.ColumnElement[bool]:
    name = sa.func.lower(_FILES.c.name)
    ends = sa.or_(*(name.like(f"%.{extension}") for extension in _CAD))
    return _VERSIONS.c.file_id.in_(sa.select(_FILES.c.id).where(ends))


def upgrade() -> None:
    # Read in the background, one at a time, once the application has started.
    waiting = _VERSIONS.update().where(_of_cad(), _VERSIONS.c.analysis == "none")
    op.execute(waiting.values(analysis="pending"))


def downgrade() -> None:
    op.execute(_VERSIONS.update().where(_of_cad()).values(analysis="none", details=None))
