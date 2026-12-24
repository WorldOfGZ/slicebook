"""Files are read again: the pictures of their plates were small, with a lot of nothing around.

Revision: 0018
Previous: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

_VERSIONS = sa.table("file_versions", sa.column("analysis", sa.String()))


def upgrade() -> None:
    # In the background, one at a time, once the application has started. Until then, and if a file
    # is away, what was read before stays.
    op.execute(_VERSIONS.update().where(_VERSIONS.c.analysis == "done").values(analysis="pending"))


def downgrade() -> None:
    """Nothing to undo: the new pictures are shown as well."""
