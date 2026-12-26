"""One list of articles for every project, with one price for each (docs/adr/0048).

Lines that had the same name, whatever its case, its accents and its spaces, now share an article.
It has the last name and the last price that it got. A project that had it twice needs both.

Revision: 0039
Previous: 0038
"""

import unicodedata
import uuid
from collections import defaultdict
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None

_MOST = 9999
_ARTICLES = sa.table(
    "articles",
    sa.column("id", sa.Uuid()),
    sa.column("name", sa.String()),
    sa.column("reference", sa.String()),
    sa.column("link", sa.String()),
    sa.column("price", sa.Float()),
    sa.column("pack", sa.Integer()),
    sa.column("created_at", sa.DateTime()),
    sa.column("updated_at", sa.DateTime()),
    # Only copied.
    sa.column("created_by", sa.String()),
)
_HARDWARE = sa.table(
    "hardware",
    sa.column("id", sa.Uuid()),
    sa.column("project_id", sa.Uuid()),
    sa.column("article_id", sa.Uuid()),
    sa.column("name", sa.String()),
    sa.column("quantity", sa.Integer()),
    sa.column("price", sa.Float()),
    sa.column("created_at", sa.DateTime()),
    sa.column("updated_at", sa.DateTime()),
    # Only copied.
    sa.column("created_by", sa.String()),
)


def _key(name: str) -> str:
    """As in services/articles.py, which may change."""
    text = unicodedata.normalize("NFKD", name.casefold().replace("\N{MULTIPLICATION SIGN}", "x"))
    return "".join(one for one in text if not one.isspace() and not unicodedata.combining(one))


def _of_every_row() -> list[sa.Column[Any]]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "article_categories",
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("shape", sa.String(length=40), nullable=False),
        *_of_every_row(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_article_categories")),
    )
    op.create_table(
        "articles",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        sa.Column("reference", sa.String(length=80), nullable=False),
        sa.Column("link", sa.String(length=2000), nullable=False),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("pack", sa.Integer(), nullable=False),
        *_of_every_row(),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["article_categories.id"],
            name=op.f("fk_articles_category_id_article_categories"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_articles")),
    )
    with op.batch_alter_table("hardware") as hardware:
        hardware.add_column(sa.Column("article_id", sa.Uuid(), nullable=True))
    _gather()
    with op.batch_alter_table("hardware") as hardware:
        hardware.alter_column("article_id", existing_type=sa.Uuid(), nullable=False)
        hardware.drop_column("name")
        hardware.drop_column("price")
        hardware.create_foreign_key(
            op.f("fk_hardware_article_id_articles"), "articles", ["article_id"], ["id"]
        )
        hardware.create_unique_constraint(
            op.f("uq_hardware_project_id"), ["project_id", "article_id"]
        )
    # What the library says of them is written again at the next start.
    op.execute("UPDATE projects SET copies_due = 1 WHERE id IN (SELECT project_id FROM hardware)")


def _gather() -> None:
    connection = op.get_bind()
    alike: defaultdict[str, list[Any]] = defaultdict(list)
    # The last one that someone wrote first.
    rows = _HARDWARE.select().order_by(_HARDWARE.c.updated_at.desc(), _HARDWARE.c.id.desc())
    for row in connection.execute(rows):
        alike[_key(row.name)].append(row)
    for lines in alike.values():
        article, first = uuid.uuid7(), min(lines, key=lambda one: (one.created_at, one.id))
        connection.execute(
            _ARTICLES.insert().values(
                id=article,
                name=lines[0].name,
                reference="",
                link="",
                price=next((one.price for one in lines if one.price is not None), None),
                pack=1,
                created_at=first.created_at,
                updated_at=lines[0].updated_at,
                created_by=first.created_by,
            )
        )
        for same in _by_project(lines).values():
            kept, *others = sorted(same, key=lambda one: one.id)
            quantity = min(_MOST, sum(one.quantity for one in same))
            connection.execute(
                _HARDWARE.update()
                .where(_HARDWARE.c.id == kept.id)
                .values(article_id=article, quantity=quantity)
            )
            gone = [one.id for one in others]
            connection.execute(_HARDWARE.delete().where(_HARDWARE.c.id.in_(gone)))


def _by_project(lines: list[Any]) -> dict[uuid.UUID, list[Any]]:
    found: defaultdict[uuid.UUID, list[Any]] = defaultdict(list)
    for one in lines:
        found[one.project_id].append(one)
    return found


def downgrade() -> None:
    with op.batch_alter_table("hardware") as hardware:
        hardware.add_column(
            sa.Column("name", sa.String(length=120), nullable=False, server_default="")
        )
        hardware.add_column(sa.Column("price", sa.Float(), nullable=True))
    article = _ARTICLES.c.id == _HARDWARE.c.article_id
    each = sa.func.round(_ARTICLES.c.price / _ARTICLES.c.pack, 6)
    op.execute(
        _HARDWARE.update().values(
            name=sa.select(_ARTICLES.c.name).where(article).scalar_subquery(),
            price=sa.select(each).where(article).scalar_subquery(),
        )
    )
    with op.batch_alter_table("hardware") as hardware:
        hardware.alter_column("name", existing_type=sa.String(length=120), server_default=None)
        hardware.drop_constraint(op.f("fk_hardware_article_id_articles"), type_="foreignkey")
        hardware.drop_constraint(op.f("uq_hardware_project_id"), type_="unique")
        hardware.drop_column("article_id")
    op.drop_table("articles")
    op.drop_table("article_categories")
