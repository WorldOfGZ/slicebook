"""The 3MF that are there are read again: the photos that came with them were left out.

Revision: 0020
Previous: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

_FILES = sa.table("files", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))
_VERSIONS = sa.table(
    "file_versions", sa.column("file_id", sa.Uuid()), sa.column("analysis", sa.String())
)


def upgrade() -> None:
    # In the background, one at a time, once the application has started. What was read before stays
    # until then.
    projects = sa.select(_FILES.c.id).where(sa.func.lower(_FILES.c.name).like("%.3mf"))
    done = _VERSIONS.update().where(
        _VERSIONS.c.file_id.in_(projects), _VERSIONS.c.analysis == "done"
    )
    op.execute(done.values(analysis="pending"))


def downgrade() -> None:
    """Nothing to undo: an older version does not look at the photos."""
