"""A print can be recognised by the picture of its plate, and found after it ended (docs/adr/0042).

The 3MF that are there are read again: nothing said what their pictures look like.

Revision: 0033
Previous: 0032
"""

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

_OFFERS = sa.table("offers", sa.column("sure", sa.Boolean()), sa.column("clue", sa.String()))
_FILES = sa.table("files", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))
_VERSIONS = sa.table(
    "file_versions", sa.column("file_id", sa.Uuid()), sa.column("analysis", sa.String())
)
_WAITING = sa.table(
    "waiting_files", sa.column("name", sa.String()), sa.column("analysis", sa.String())
)


def _is_3mf(name: sa.ColumnElement[str]) -> sa.ColumnElement[bool]:
    return sa.func.lower(name).like("%.3mf")


def upgrade() -> None:
    with op.batch_alter_table("offers") as offers:
        offers.add_column(sa.Column("clue", sa.String(40), nullable=True))
        offers.add_column(
            sa.Column("dated", sa.Boolean(), nullable=False, server_default=sa.true())
        )
    op.execute(_OFFERS.update().where(sa.not_(_OFFERS.c.sure)).values(clue="name"))
    with op.batch_alter_table("offers") as offers:
        offers.drop_column("sure")
        # The model gives the default, as for every other column.
        offers.alter_column("dated", existing_type=sa.Boolean(), server_default=None)
    # In the background, as in 0029.
    projects = sa.select(_FILES.c.id).where(_is_3mf(_FILES.c.name))
    for table, chosen in (
        (_VERSIONS, _VERSIONS.c.file_id.in_(projects)),
        (_WAITING, _is_3mf(_WAITING.c.name)),
    ):
        done = table.update().where(chosen, table.c.analysis == "done")
        op.execute(done.values(analysis="pending"))


def downgrade() -> None:
    with op.batch_alter_table("offers") as offers:
        offers.add_column(sa.Column("sure", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.execute(_OFFERS.update().where(_OFFERS.c.clue.is_not(None)).values(sure=False))
    with op.batch_alter_table("offers") as offers:
        offers.alter_column("sure", existing_type=sa.Boolean(), server_default=None)
        offers.drop_column("dated")
        offers.drop_column("clue")
