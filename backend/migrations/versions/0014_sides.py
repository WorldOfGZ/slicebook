"""Which side of an object is down.

Revision: 0014
Previous: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("file_versions") as versions:
        versions.add_column(sa.Column("side", sa.Integer(), nullable=False, server_default="0"))
    with op.batch_alter_table("file_versions") as versions:
        versions.alter_column("side", server_default=None)


def downgrade() -> None:
    with op.batch_alter_table("file_versions") as versions:
        versions.drop_column("side")
