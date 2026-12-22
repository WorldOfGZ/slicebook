"""Settings of integrations, and the spools and the cost of prints.

Revision: 0009
Previous: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integrations",
        sa.Column("integration", sa.String(length=40), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_integrations")),
        sa.UniqueConstraint("integration", name=op.f("uq_integrations_integration")),
    )
    with op.batch_alter_table("prints") as prints:
        prints.add_column(
            sa.Column("spools", sa.JSON(), nullable=False, server_default=sa.text("'[]'"))
        )
        prints.add_column(sa.Column("cost", sa.JSON(), nullable=True))
    with op.batch_alter_table("prints") as prints:
        prints.alter_column("spools", server_default=None)


def downgrade() -> None:
    with op.batch_alter_table("prints") as prints:
        prints.drop_column("cost")
        prints.drop_column("spools")
    op.drop_table("integrations")
