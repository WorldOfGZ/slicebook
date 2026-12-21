"""Projects, their files and versions, notes, photos and links. Tokens for one project.

Revision: 0003
Previous: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_TABLES = (
    "projects",
    "project_members",
    "files",
    "file_versions",
    "notes",
    "photos",
    "project_links",
    "uploads",
)


def _create(table: str, *columns: sa.Column[object] | sa.Constraint) -> None:
    """Create a table with the columns that every table has."""
    op.create_table(
        table,
        *columns,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
    )


def _parent(table: str, column: str, parent: str) -> sa.ForeignKeyConstraint:
    """A row that goes away with another."""
    name = op.f(f"fk_{table}_{column}_{parent}")
    return sa.ForeignKeyConstraint([column], [f"{parent}.id"], name=name, ondelete="CASCADE")


def upgrade() -> None:
    _create(
        "projects",
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("folder", sa.String(length=120), nullable=False),
        sa.Column("moving_from", sa.String(length=120), nullable=True),
        sa.Column("copies_due", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("folder", name=op.f("uq_projects_folder")),
    )
    _create(
        "project_members",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False),
        _parent("project_members", "project_id", "projects"),
        _parent("project_members", "user_id", "users"),
        sa.UniqueConstraint("project_id", "user_id", name=op.f("uq_project_members_project_id")),
    )
    _create(
        "files",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("moving_from", sa.String(length=120), nullable=True),
        sa.Column("role", sa.String(length=40), nullable=False),
        sa.Column("last_number", sa.Integer(), nullable=False),
        _parent("files", "project_id", "projects"),
        sa.UniqueConstraint("project_id", "name", name=op.f("uq_files_project_id")),
    )
    _create(
        "file_versions",
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=140), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        _parent("file_versions", "file_id", "files"),
        sa.UniqueConstraint("file_id", "number", name=op.f("uq_file_versions_file_id")),
    )
    _create(
        "notes",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("filename", sa.String(length=140), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        _parent("notes", "project_id", "projects"),
    )
    _create(
        "photos",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("caption", sa.String(length=200), nullable=False),
        sa.Column("filename", sa.String(length=140), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        _parent("photos", "project_id", "projects"),
    )
    _create(
        "project_links",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("url", sa.String(length=2000), nullable=False),
        _parent("project_links", "project_id", "projects"),
    )
    _create(
        "uploads",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        _parent("uploads", "project_id", "projects"),
        _parent("uploads", "user_id", "users"),
    )
    with op.batch_alter_table("api_tokens") as tokens:
        tokens.add_column(sa.Column("project_id", sa.Uuid(), nullable=True))
        tokens.create_foreign_key(
            op.f("fk_api_tokens_project_id_projects"),
            "projects",
            ["project_id"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    # Without its limit, such a token would reach everything.
    op.execute("DELETE FROM api_tokens WHERE project_id IS NOT NULL")
    with op.batch_alter_table("api_tokens") as tokens:
        tokens.drop_constraint(op.f("fk_api_tokens_project_id_projects"), type_="foreignkey")
        tokens.drop_column("project_id")
    for table in reversed(_TABLES):
        op.drop_table(table)
