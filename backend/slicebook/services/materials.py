"""The filaments of files and of prints, and what the spools say of their price (docs/adr/0027).

A sliced file says a material and a colour, never a spool. The spool that fits both is the one that
it will most likely be printed with. Without it, the other spools of that material say what it
usually costs.
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from statistics import median
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.integrations.contract import FilamentSource, Spool, material_name
from slicebook.metadata.values import sane
from slicebook.models import FileVersion, Print
from slicebook.services import colors, integrations

type Plate = dict[str, Any]

# How different two colours may look and still have the same name. As in the interface, which
# proposes a spool for a print (filament.ts).
_NEAR: Final = 15


@dataclass(frozen=True)
class Filament:
    """Filament of a file or of a print."""

    grams: float
    material: str | None = None
    # As #rrggbb.
    color: str | None = None


@dataclass(frozen=True)
class Price:
    """What the spools say of a filament."""

    per_kg: float
    # None when it is the middle price of those of its material.
    spool: Spool | None = None


class Shelf:
    """The spools, by material."""

    def __init__(self, spools: Iterable[Spool] = ()) -> None:
        """The last used one comes first."""
        self._spools: dict[str, list[Spool]] = {}
        for spool in spools:
            if spool.material:
                self._spools.setdefault(material_name(spool.material), []).append(spool)

    def of(self, material: str) -> list[Spool]:
        """All those of a material."""
        return self._spools.get(material_name(material), [])

    def price(self, filament: Filament) -> Price | None:
        """The spool of the same material and colour, or else what its material usually costs."""
        prices = {
            spool.id: spool.price_per_kg
            for spool in self.of(filament.material or "")
            if spool.price_per_kg is not None
        }
        if not prices:
            return None
        near = [
            (distance, spool)
            for spool in self.of(filament.material or "")
            if spool.id in prices and (distance := _distance(spool.color, filament.color)) <= _NEAR
        ]
        if not near:
            return Price(median(prices.values()))
        # The first of those that are as near: the last used one.
        _, spool = min(near, key=lambda one: one[0])
        return Price(prices[spool.id], spool)


def _distance(one: str | None, other: str | None) -> float:
    if not one or not other:
        return math.inf
    return colors.difference(one, other)


def alike(one: Filament, other: Filament) -> bool:
    """Whether they look like the same filament."""
    same = material_name(one.material or "") == material_name(other.material or "")
    return same and _distance(one.color, other.color) <= _NEAR


def shelf(db: Session) -> Shelf:
    """The spools at hand, as they were a moment ago: their prices hardly move."""
    found = integrations.switched_on(db, FilamentSource)
    return Shelf(integrations.lately(found, lambda one: one.spools(), []) if found else ())


# What files say


def sliced(details: dict[str, Any] | None) -> list[Plate]:
    """The plates that say what they take."""
    plates = (details or {}).get("plates", [])
    return [plate for plate in plates if seconds(plate) or weight(plate)]


def seconds(plate: Plate) -> int:
    """How long it takes. A file that was read by an older version may say anything."""
    return sane(plate["seconds"]) or 0


def weight(plate: Plate) -> float:
    """In grams, from its filaments when it does not say it."""
    return sane(plate["grams"]) or sum(sane(one["grams"]) or 0 for one in plate["filaments"])


def of_plates(plates: Iterable[Plate]) -> list[Filament]:
    """Their filaments, each one once."""
    found: dict[tuple[str, str | None], Filament] = {}
    for plate in plates:
        for one in _of_plate(plate):
            key = (material_name(one.material or ""), one.color)
            known = found.get(key)
            found[key] = replace(one, grams=one.grams + known.grams) if known else one
    return list(found.values())


def _of_plate(plate: Plate) -> list[Filament]:
    grams = weight(plate)
    known = [
        Filament(sane(one["grams"]) or 0, one["type"], one["color"]) for one in plate["filaments"]
    ]
    if used := [one for one in known if one.grams]:
        return share(grams, used)
    if not grams:
        return []
    # Several, and nobody says how much of each: their weight has no material.
    return [replace(known[0] if len(known) == 1 else Filament(0), grams=grams)]


def share(grams: float, filaments: Sequence[Filament]) -> list[Filament]:
    """A weight, in the same proportions. What is lost between two colours is part of it."""
    whole = sum(one.grams for one in filaments)
    if not 0 < whole < math.inf:
        # So little that nothing is left once rounded: nobody can say which one gave more.
        return [replace(one, grams=grams / len(filaments)) for one in filaments]
    return [replace(one, grams=grams * (one.grams / whole)) for one in filaments]


def not_given(entry: Print, grams: float, details: dict[str, Any] | None) -> list[Filament]:
    """What a print took from no spool: what its file announces, and that no spool gave."""
    plates = [plate for plate in sliced(details) if entry.plate in {None, plate.get("number")}]
    announced = of_plates(plates)
    taken = [Filament(used["grams"], used["material"], used["color"]) for used in entry.spools]
    others = [
        one for one in announced if not any(alike(one, other) for other in taken)
    ] or announced
    return share(grams, others) if others else [Filament(grams)]


# What is asked in the settings


@dataclass(frozen=True)
class Material:
    """A material that sliced files use, and what its spools say."""

    # As it is compared (``material_name``).
    name: str
    files: int
    spools: int
    # Those whose price is not known.
    unpriced: int
    # Of a kilogram. None when no spool has a price.
    lowest: float | None
    highest: float | None
    # The names of those that are given as worth nothing, and count at the price of their kind.
    zero: list[str]


def used(db: Session) -> list[Material]:
    """The materials of the sliced files, the most used first."""
    files: dict[str, set[Any]] = {}
    query = select(FileVersion.file_id, FileVersion.details).where(FileVersion.details.is_not(None))
    for file_id, details in db.execute(query):
        for one in of_plates(sliced(details)):
            if name := material_name(one.material or ""):
                files.setdefault(name, set()).add(file_id)
    if not files:
        return []
    known = shelf(db)
    found = [_describe(name, len(those), known.of(name)) for name, those in files.items()]
    return sorted(found, key=lambda one: (-one.files, one.name))


def _describe(name: str, files: int, spools: Sequence[Spool]) -> Material:
    prices = [spool.price_per_kg for spool in spools if spool.price_per_kg is not None]
    return Material(
        name,
        files,
        spools=len(spools),
        unpriced=len(spools) - len(prices),
        lowest=min(prices, default=None),
        highest=max(prices, default=None),
        zero=[spool.name for spool in spools if spool.zero_price],
    )
