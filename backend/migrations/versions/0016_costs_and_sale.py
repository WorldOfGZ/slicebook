"""The margin leaves the cost, and becomes a part of the selling price (docs/adr/0025).

It was added to the cost, so 50 % on 10 made 15. It is now counted on the price, where the same 15
is a margin of 33.3 %: the setting is converted, and no price moves.

Revision: 0016
Previous: 0015
"""

from collections.abc import Callable
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

type Values = dict[str, Any]

_PRINTS = sa.table("prints", sa.column("id", sa.Uuid()), sa.column("cost", sa.JSON()))
_TRASH = sa.table("trash", sa.column("id", sa.Uuid()), sa.column("content", sa.JSON()))
_SETTINGS = sa.table(
    "integrations", sa.column("integration", sa.String()), sa.column("settings", sa.JSON())
)
_NEW = ("preparation", "hourly_price", "failures", "tax")


def _margin_apart(cost: Values) -> Values:
    parts = dict(cost["parts"])
    margin = parts.pop("margin", None)
    if margin is None:
        return {**cost, "basis": {}, "sale": None}
    price = cost["total"]
    sale = {"price": price, "before_tax": price, "margin": margin, "tax": 0}
    total = round(price - margin, 2)
    return {**cost, "total": total, "parts": parts, "basis": {}, "sale": sale}


def _margin_within(cost: Values) -> Values:
    known = {name: cost[name] for name in ("total", "currency", "parts")}
    if not (sale := cost.get("sale")) or not sale["margin"]:
        return known
    parts = {**known["parts"], "margin": sale["margin"]}
    return {**known, "total": sale["before_tax"], "parts": parts}


def _each_cost(change: Callable[[Values], Values]) -> None:
    connection = op.get_bind()
    for entry in connection.execute(sa.select(_PRINTS)).all():
        if entry.cost:
            connection.execute(
                _PRINTS.update().where(_PRINTS.c.id == entry.id).values(cost=change(entry.cost))
            )
    # What was deleted can come back.
    for entry in connection.execute(sa.select(_TRASH)).all():
        prints = (entry.content or {}).get("prints", [])
        if any(one.get("cost") for one in prints):
            changed = [
                {**one, "cost": change(one["cost"])} if one.get("cost") else one for one in prints
            ]
            connection.execute(
                _TRASH.update()
                .where(_TRASH.c.id == entry.id)
                .values(content={**entry.content, "prints": changed})
            )


def _settings(change: Callable[[Values], Values]) -> None:
    connection = op.get_bind()
    ours = _SETTINGS.c.integration == "cost"
    settings = connection.scalar(sa.select(_SETTINGS.c.settings).where(ours))
    if settings:
        connection.execute(_SETTINGS.update().where(ours).values(settings=change(settings)))


def upgrade() -> None:
    _each_cost(_margin_apart)

    def convert(settings: Values) -> Values:
        margin = settings.get("margin") or 0
        return {**settings, "margin": round(100 * margin / (100 + margin), 4)}

    _settings(convert)


def downgrade() -> None:
    _each_cost(_margin_within)

    def convert(settings: Values) -> Values:
        margin = settings.get("margin") or 0
        known = {name: value for name, value in settings.items() if name not in _NEW}
        return {**known, "margin": min(1000, round(100 * margin / (100 - margin), 2))}

    _settings(convert)
