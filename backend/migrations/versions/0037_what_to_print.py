"""What people want to print next, and how many times.

Revision: 0037
Previous: 0036
"""

import sqlalchemy as sa
from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "planned_prints",
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("plate", sa.Integer(), nullable=True),
        sa.Column("copies", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_planned_prints")),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["file_versions.id"],
            name=op.f("fk_planned_prints_version_id_file_versions"),
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("planned_prints")
