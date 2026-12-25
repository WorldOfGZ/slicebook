"""The filament that prints used, added up: when, which one, and what was lost.

It comes from the prints that people wrote down, and from nothing else: what a spool weighs says
neither what it was used for, nor what came of it.
"""

import uuid
from bisect import bisect_right
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from itertools import pairwise
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.integrations.contract import material_name
from slicebook.models import FileVersion, Print, User
from slicebook.services import costs, instance, made, materials, prints, spools
from slicebook.services.materials import Filament

# In grams. Weights are rounded one filament after the other.
_ROUNDED: Final = 0.5

type _Details = dict[uuid.UUID, dict[str, Any] | None]


@dataclass
class Amount:
    """Filament, in grams, and how much of it gave nothing."""

    grams: float = 0
    lost: float = 0

    def add(self, grams: float, share: float) -> None:
        """Count some more, of which a share is lost."""
        self.grams += grams
        self.lost += grams * share


@dataclass
class Step(Amount):
    """What was used from a moment to the next step."""

    start: datetime = field(kw_only=True)


@dataclass
class OfMaterial(Amount):
    """What was used of a material. None for the filament that nobody knows more of."""

    material: str | None = field(kw_only=True)


@dataclass
class OfFilament(OfMaterial):
    """What was used of a filament, from one spool or from several that are the same."""

    # Of its spools. None when no spool was chosen.
    name: str | None = field(kw_only=True)
    color: str | None = field(kw_only=True)
    look: dict[str, Any] | None = None


@dataclass
class Paid:
    """What the filament cost, for the prints whose cost is known."""

    currency: str
    # What it is the price of: some prints may have no cost.
    grams: float = 0
    price: float = 0
    lost: float = 0


@dataclass
class Use:
    """What the prints of some time used."""

    # The first print that says what it used, whatever the time that is asked about.
    first: datetime | None = None
    prints: int = 0
    # Those that do not say what they used.
    silent: int = 0
    total: Amount = field(default_factory=Amount)
    paid: Paid | None = None
    steps: list[Step] = field(default_factory=list)
    filaments: list[OfFilament] = field(default_factory=list)
    materials: list[OfMaterial] = field(default_factory=list)


@dataclass(frozen=True)
class _Part:
    """The filament of a print that came from one spool, or from none."""

    filament: Filament
    spool: spools.Used | None = None


def add_up(db: Session, user: User, between: Sequence[datetime], spool: str | None = None) -> Use:
    """What the prints that an account can see used, from each moment to the next one.

    With a spool, only what came from it, and nothing of prices: they are those of whole prints.
    """
    moments = sorted(set(between))
    found = Use(steps=[Step(start=start) for start, _end in pairwise(moments)])
    if not instance.read(db).print_journal:
        return found
    entries = prints.visible(db, user)
    details = _details(db, entries)
    source = spools.source(db) if spool else None
    counted: list[Print] = []
    by_filament: dict[tuple[str | None, ...], OfFilament] = {}
    by_material: dict[str, OfMaterial] = {}
    for entry in entries:
        parts = [
            part
            for part in _parts(entry, details)
            if spool is None or _is(part.spool, spool, source)
        ]
        if parts:
            found.first = found.first or entry.printed_at
        elif spool is not None:
            continue
        if not moments[0] <= entry.printed_at < moments[-1]:
            continue
        if not parts:
            found.silent += 1
            continue
        found.prints += 1
        counted.append(entry)
        share = made.lost_share(entry)
        step = found.steps[bisect_right(moments, entry.printed_at) - 1]
        for part in parts:
            filament, name = part.filament, part.spool["name"] if part.spool else None
            material = material_name(filament.material or "")
            kind = by_filament.setdefault(
                (name, material, filament.color),
                OfFilament(name=name, material=filament.material, color=filament.color),
            )
            # Older prints only have one colour of it.
            kind.look = kind.look or (part.spool or {}).get("look")
            for amount in (
                found.total,
                step,
                kind,
                by_material.setdefault(material, OfMaterial(material=filament.material)),
            ):
                amount.add(filament.grams, share)
    found.filaments = _gathered(by_filament.values())
    found.materials = sorted(by_material.values(), key=lambda one: -one.grams)
    if spool is None and costs.shown(db):
        found.paid = _paid(counted)
    return found


def _gathered(found: Iterable[OfFilament]) -> list[OfFilament]:
    """The most used ones first.

    Without a spool, only a file says the colour, and a slicer writes the white of one day a little
    darker the next: those that look the same are one filament.
    """
    kept: list[OfFilament] = []
    for one in sorted(found, key=lambda one: -one.grams):
        if same := next((other for other in kept if _alike(one, other)), None):
            same.grams += one.grams
            same.lost += one.lost
        else:
            kept.append(one)
    return sorted(kept, key=lambda one: -one.grams)


def _alike(one: OfFilament, other: OfFilament) -> bool:
    if one.name is not None or other.name is not None:
        return False
    return materials.alike(
        Filament(one.grams, one.material, one.color),
        Filament(other.grams, other.material, other.color),
    )


def _is(used: spools.Used | None, spool: str, source: str | None) -> bool:
    return used is not None and used["id"] == spool and used["source"] == source


def _parts(entry: Print, details: _Details) -> Iterator[_Part]:
    """What a print used: from its spools, then the rest as its cost or its file describes it."""
    for used in entry.spools:
        yield _Part(Filament(used["grams"], used["material"], used["color"]), used)
    if rest := _rest(entry):
        file = details.get(entry.version_id) if entry.version_id else None
        yield from map(_Part, _priced(entry, rest) or materials.not_given(entry, rest, file))


def _rest(entry: Print) -> float:
    """What no spool gave."""
    return max(0, round((entry.grams or 0) - sum(used["grams"] for used in entry.spools), 2))


def _priced(entry: Print, rest: float) -> list[Filament]:
    """The same, in the words of its cost, which stay once the file is gone.

    Not when the spools were changed while costs were switched off: they are of two moments.
    """
    priced = (entry.cost or {}).get("filaments", [])[len(entry.spools) :]
    known = [Filament(one["grams"], one["material"], one["color"]) for one in priced]
    same = abs(sum(one.grams for one in known) - rest) < _ROUNDED
    return materials.share(rest, known) if known and same else []


def _details(db: Session, entries: Sequence[Print]) -> _Details:
    """What the files say, only for the prints that have nothing else to tell their filament."""
    wanted = {
        entry.version_id
        for entry in entries
        if entry.version_id and (rest := _rest(entry)) and not _priced(entry, rest)
    }
    query = select(FileVersion.id, FileVersion.details).where(FileVersion.id.in_(wanted))
    return {version_id: details for version_id, details in db.execute(query)}


def _paid(entries: Sequence[Print]) -> Paid | None:
    """In the currency of the last one: amounts of two currencies do not add up."""
    priced = [(entry, entry.cost) for entry in entries if entry.cost]
    if not priced:
        return None
    found = Paid(priced[-1][1]["currency"])
    for entry, cost in priced:
        if cost["currency"] != found.currency:
            continue
        price = cost["parts"].get("filament", 0)
        found.grams += sum(used["grams"] for used in entry.spools) + _rest(entry)
        found.price += price
        found.lost += price * made.lost_share(entry)
    return found
