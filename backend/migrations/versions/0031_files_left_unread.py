"""Files that an update left aside are read again.

An update reads the sliced files again. Until then, one that the disk refused at that moment was
taken as read, with what an older version had found in it, or as impossible to read.

Revision: 0031
Previous: 0030
"""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

_TABLES = [
    sa.table(name, sa.column("analysis", sa.String()), sa.column("details", sa.JSON()))
    for name in ("file_versions", "waiting_files")
]


def upgrade() -> None:
    # In the background, as in 0023. Since 0020, what is read always gives the number of photos.
    for table in _TABLES:
        old = sa.func.json_type(table.c.details, "$.photos").is_(None)
        # Nobody knows which of those that failed were only refused.
        left = sa.or_(table.c.analysis == "failed", sa.and_(table.c.analysis == "done", old))
        op.execute(table.update().where(left).values(analysis="pending"))


def downgrade() -> None:
    # An older version does not know this state.
    for table in _TABLES:
        op.execute(table.update().where(table.c.analysis == "away").values(analysis="pending"))
