"""What someone said of the job under way on a printer, until it ends.

Revision: 0022
Previous: 0021
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("printers") as printers:
        printers.add_column(sa.Column("claimed", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("printers") as printers:
        printers.drop_column("claimed")
