"""The name a version was sent with, when it is not the one of its file.

Revision: 0008
Previous: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("file_versions", sa.Column("sent_as", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("file_versions", "sent_as")
