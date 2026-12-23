"""The projects that are there are read again: the filaments of their plates were left out.

Revision: 0024
Previous: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

_FILES = sa.table("files", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))
_VERSIONS = sa.table(
    "file_versions", sa.column("file_id", sa.Uuid()), sa.column("analysis", sa.String())
)


def upgrade() -> None:
    # In the background, as in 0023: after an older version, both are done at once.
    projects = sa.select(_FILES.c.id).where(sa.func.lower(_FILES.c.name).like("%.3mf"))
    done = _VERSIONS.update().where(
        _VERSIONS.c.file_id.in_(projects), _VERSIONS.c.analysis == "done"
    )
    op.execute(done.values(analysis="pending"))


def downgrade() -> None:
    """Nothing to undo: an older version shows the same plates."""
