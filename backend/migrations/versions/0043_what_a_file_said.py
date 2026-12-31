"""What a file said before it was read again, and does not say any more (docs/adr/0055).

Revision: 0043
Previous: 0042
"""

import sqlalchemy as sa
from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("file_versions") as versions:
        versions.add_column(sa.Column("lost", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("file_versions") as versions:
        versions.drop_column("lost")
