"""The file or the photo that stands for a project.

Revision: 0012
Previous: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("cover", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("projects", "cover")
