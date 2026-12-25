"""A printer that proves who it is stays the only one that gets its secret (docs/adr/0042).

Revision: 0034
Previous: 0033
"""

import sqlalchemy as sa
from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("printers") as printers:
        printers.add_column(sa.Column("identity", sa.String(64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("printers") as printers:
        printers.drop_column("identity")
