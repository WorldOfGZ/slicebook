"""What failed on a plate whose other objects are good (docs/adr/0038).

The sliced files that are there are read again: the objects of their plates were not told apart.

Revision: 0029
Previous: 0028
"""

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

_FILES = sa.table("files", sa.column("id", sa.Uuid()), sa.column("name", sa.String()))
_VERSIONS = sa.table(
    "file_versions", sa.column("file_id", sa.Uuid()), sa.column("analysis", sa.String())
)
_SLICED = (".3mf", ".gcode", ".gco")


def upgrade() -> None:
    for table, name in (("prints", "failed_pieces"), ("offers", "stopped")):
        with op.batch_alter_table(table) as rows:
            rows.add_column(sa.Column(name, sa.JSON(), nullable=False, server_default="[]"))
        with op.batch_alter_table(table) as rows:
            # The model gives the default, as for every other column.
            rows.alter_column(name, existing_type=sa.JSON(), server_default=None)
    with op.batch_alter_table("prints") as prints:
        prints.add_column(sa.Column("lost", sa.Float(), nullable=True))
    # In the background, as in 0023: whoever comes from before it only waits once.
    name = sa.func.lower(_FILES.c.name)
    sliced = sa.select(_FILES.c.id).where(sa.or_(*(name.like(f"%{end}") for end in _SLICED)))
    done = _VERSIONS.update().where(_VERSIONS.c.file_id.in_(sliced), _VERSIONS.c.analysis == "done")
    op.execute(done.values(analysis="pending"))


def downgrade() -> None:
    with op.batch_alter_table("prints") as prints:
        prints.drop_column("lost")
        prints.drop_column("failed_pieces")
    with op.batch_alter_table("offers") as offers:
        offers.drop_column("stopped")
