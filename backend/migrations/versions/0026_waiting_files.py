"""Files that arrived before anyone said which project they are for.

Revision: 0026
Previous: 0025
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "waiting_files",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("filename", sa.String(length=140), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("analysis", sa.String(length=40), nullable=False),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("shape", sa.JSON(), nullable=True),
        sa.Column("picture", sa.JSON(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_waiting_files_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_waiting_files")),
        sa.UniqueConstraint("filename", name=op.f("uq_waiting_files_filename")),
    )
    with op.batch_alter_table("uploads") as uploads:
        uploads.alter_column("project_id", existing_type=sa.Uuid(), nullable=True)


def downgrade() -> None:
    # Those of a file without a project have nowhere to go. The files that wait stay in the library.
    op.execute("DELETE FROM uploads WHERE project_id IS NULL")
    with op.batch_alter_table("uploads") as uploads:
        uploads.alter_column("project_id", existing_type=sa.Uuid(), nullable=False)
    op.drop_table("waiting_files")
