"""Each printer has its own prices, even one that nothing links (docs/adr/0026).

Revision: 0017
Previous: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Apply this change."""
    with op.batch_alter_table("printers") as printers:
        printers.alter_column("integration", existing_type=sa.String(length=40), nullable=True)
        printers.add_column(sa.Column("slicer_name", sa.String(length=100), nullable=True))
        printers.add_column(sa.Column("costs", sa.JSON(), nullable=False, server_default="{}"))
    with op.batch_alter_table("printers") as printers:
        printers.alter_column("costs", server_default=None)


def downgrade() -> None:
    """Undo this change. Printers that nothing links have no place there."""
    op.execute("DELETE FROM printers WHERE integration IS NULL")
    with op.batch_alter_table("printers") as printers:
        printers.drop_column("costs")
        printers.drop_column("slicer_name")
        printers.alter_column("integration", existing_type=sa.String(length=40), nullable=False)
