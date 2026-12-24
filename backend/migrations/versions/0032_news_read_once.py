"""An account keeps the last version whose changes it read: read once, on any device.

Nobody's is known yet. Browsers give what they remembered.

Revision: 0032
Previous: 0031
"""

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as users:
        users.add_column(sa.Column("news_read", sa.String(40), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as users:
        users.drop_column("news_read")
