"""What small pictures show of a photo that they cut. Until someone moves it, the middle.

Revision: 0021
Previous: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("photos") as photos:
        photos.add_column(sa.Column("framing", sa.Integer(), nullable=False, server_default="50"))
    with op.batch_alter_table("photos") as photos:
        photos.alter_column("framing", server_default=None)


def downgrade() -> None:
    with op.batch_alter_table("photos") as photos:
        photos.drop_column("framing")
