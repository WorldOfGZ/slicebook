"""What a photo weighs, to say the room that a project takes without asking the library.

The files are not looked at here: the library may be away. services/photos.py fills in those that
are there already, in the background.

Revision: 0035
Previous: 0034
"""

import sqlalchemy as sa
from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("photos") as photos:
        photos.add_column(sa.Column("size", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("photos") as photos:
        photos.drop_column("size")
