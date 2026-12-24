"""One print of a file may make several complete objects (docs/adr/0039).

Revision: 0030
Previous: 0029
"""

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("files") as files:
        files.add_column(sa.Column("yields", sa.Integer(), nullable=False, server_default="1"))
    with op.batch_alter_table("files") as files:
        # The model gives the default, as for every other column.
        files.alter_column("yields", existing_type=sa.Integer(), server_default=None)


def downgrade() -> None:
    with op.batch_alter_table("files") as files:
        files.drop_column("yields")
