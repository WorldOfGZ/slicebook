"""Forget the addresses of people who deleted their own account.

The entry that said it was written after the others had been cleaned, and kept the address. No other
one is without its author: when an administrator deletes an account, their name is there, or was
taken away with their address.

Revision: 0038
Previous: 0037
"""

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE audit_log SET address = NULL WHERE action = 'account_deleted' AND actor_id IS NULL"
    )


def downgrade() -> None:
    """Nothing to undo: what was forgotten stays so."""
