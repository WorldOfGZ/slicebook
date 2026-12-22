"""Browsers that stay signed in, whose secret changes, and when a password was typed.

Revision: 0013
Previous: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

_DATES = ("confirmed_at", "renewed_at")
_OPTIONAL = ("next_fingerprint", "old_fingerprint", "replaced_at")


def upgrade() -> None:
    with op.batch_alter_table("sessions") as sessions:
        # Until now, every browser stayed signed in: nobody is signed out.
        sessions.add_column(sa.Column("kept", sa.Boolean(), nullable=False, server_default="1"))
        for name in _DATES:
            sessions.add_column(sa.Column(name, sa.DateTime(), nullable=True))
        sessions.add_column(sa.Column("next_fingerprint", sa.String(length=64), nullable=True))
        sessions.add_column(sa.Column("old_fingerprint", sa.String(length=64), nullable=True))
        sessions.add_column(sa.Column("replaced_at", sa.DateTime(), nullable=True))
    op.execute("UPDATE sessions SET confirmed_at = created_at, renewed_at = created_at")
    with op.batch_alter_table("sessions") as sessions:
        sessions.alter_column("kept", server_default=None)
        for name in _DATES:
            sessions.alter_column(name, nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("sessions") as sessions:
        for name in ("kept", *_DATES, *_OPTIONAL):
            sessions.drop_column(name)
