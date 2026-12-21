"""What files say about themselves, their pictures, their colour and what they come from.

Revision: 0005
Previous: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("files", sa.Column("color", sa.String(length=7), nullable=True))
    with op.batch_alter_table("file_versions") as versions:
        # The files that are already there are read at the next start.
        versions.add_column(
            sa.Column("analysis", sa.String(length=40), nullable=False, server_default="pending")
        )
        versions.add_column(sa.Column("details", sa.JSON(), nullable=True))
        versions.add_column(sa.Column("shape", sa.JSON(), nullable=True))
        versions.add_column(sa.Column("picture", sa.JSON(), nullable=True))
        versions.add_column(
            sa.Column("sources", sa.JSON(), nullable=False, server_default=sa.text("'[]'"))
        )
    with op.batch_alter_table("file_versions") as versions:
        versions.alter_column("analysis", server_default=None)
        versions.alter_column("sources", server_default=None)


def downgrade() -> None:
    with op.batch_alter_table("file_versions") as versions:
        for column in ("sources", "picture", "shape", "details", "analysis"):
            versions.drop_column(column)
    op.drop_column("files", "color")
