"""What a complete object takes: how many of each file, and the hardware that is bought for it.

Revision: 0027
Previous: 0026
"""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("files") as files:
        files.add_column(sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"))
    with op.batch_alter_table("files") as files:
        # The model gives the default, as for every other column.
        files.alter_column("quantity", existing_type=sa.Integer(), server_default=None)
    op.create_table(
        "hardware",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_hardware_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hardware")),
    )


def downgrade() -> None:
    op.drop_table("hardware")
    op.execute("DELETE FROM trash WHERE kind = 'hardware'")
    with op.batch_alter_table("files") as files:
        files.drop_column("quantity")
