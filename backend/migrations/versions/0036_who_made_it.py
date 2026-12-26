"""Who designed the model of a project, its licence, and the page that it comes from.

Revision: 0036
Previous: 0035
"""

import sqlalchemy as sa
from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

_NAMES = {"designer": 120, "license": 80, "origin": 2000}


def upgrade() -> None:
    with op.batch_alter_table("projects") as projects:
        for name, length in _NAMES.items():
            projects.add_column(
                sa.Column(name, sa.String(length), nullable=False, server_default="")
            )


def downgrade() -> None:
    with op.batch_alter_table("projects") as projects:
        for name in reversed(_NAMES):
            projects.drop_column(name)
