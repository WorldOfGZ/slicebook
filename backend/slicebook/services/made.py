"""What the prints of a project made: how many objects, and what one came to (docs/adr/0038).

An object is complete when each of its parts came out well once, from whichever print. What it came
to counts everything that was spent for it, what failed included. Good parts that still wait for
the others are left out: ten bodies and one pair of arms do not make one very expensive object.
"""

import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from slicebook.models import Print, Project, ProjectFile, Result
from slicebook.services import materials, recognition

type Plate = dict[str, Any]
# The name of an object, or the number of a plate whose objects are not told apart.
type Name = str | int
# A part, and the file that makes it. None for the files that the object is not made of: what they
# make takes the place of a part that failed.
type Part = tuple[uuid.UUID | None, Name]


@dataclass(frozen=True)
class Made:
    """The complete objects, with the prints that have a cost."""

    objects: int
    # What one came to. None while there is none.
    each: float | None
    currency: str


@dataclass
class _Lot:
    count: int = 0
    worth: float = 0

    def take(self, count: int) -> float:
        """What some of them are worth."""
        return self.worth * count / self.count if self.count else 0


def lost_share(entry: Print) -> float:
    """Which part of a print gave nothing, from 0 to 1."""
    if entry.result == Result.SUCCESS:
        return 0
    if entry.result == Result.PARTIAL and entry.lost is not None and entry.grams:
        return min(1, entry.lost / entry.grams)
    return 1


def lost(entry: Print) -> float | None:
    """What of the cost of a print gave nothing."""
    return round(entry.cost["total"] * lost_share(entry), 2) if entry.cost else None


def of(project: Project) -> Made | None:
    """What was made. None when nothing says what an object is made of, or what prints cost."""
    takes = _takes(project)
    priced = [entry for entry in project.prints if entry.cost]
    if not takes or not priced:
        return None
    currency = _cost(priced[-1])["currency"]
    names = {name for _file, name in takes}
    files = {version.id: file for file in project.files for version in file.versions}
    lots: defaultdict[Part, _Lot] = defaultdict(_Lot)
    spent = 0.0
    for entry in priced:
        file = files.get(entry.version_id) if entry.version_id else None
        if file is None or _cost(entry)["currency"] != currency:
            continue
        makes = list(_makes(file, entry.plate))
        if not file.quantity and not any(name in names for name, _grams in makes):
            # Another thing, such as a test.
            continue
        spent += _cost(entry)["total"]
        _stock(lots, entry, file, makes)
    objects = 0
    while _enough(takes, lots, objects + 1):
        objects += 1
    if not objects:
        return Made(0, None, currency)
    return Made(objects, round((spent - _left(takes, lots, objects)) / objects, 2), currency)


def _cost(entry: Print) -> dict[str, Any]:
    return entry.cost or {}


def _takes(project: Project) -> Counter[Part]:
    """What an object is made of."""
    found: Counter[Part] = Counter()
    for file in project.files:
        for name, _grams in _makes(file, None) if file.quantity else ():
            found[file.id, name] += file.quantity
    return found


def _makes(file: ProjectFile, number: int | None) -> Iterator[tuple[Name, float]]:
    """What a good print of a file gives, and how heavy it is.

    An older version made the same parts of the object, maybe under other names.
    """
    for plate in materials.sliced(file.shown.details):
        if number not in {None, plate["number"]}:
            continue
        pieces = plate.get("pieces") or []
        if pieces and all(piece["name"] for piece in pieces):
            yield from ((piece["name"], piece["grams"] or 0) for piece in pieces)
        else:
            yield plate["number"], materials.weight(plate)


def _stock(
    lots: defaultdict[Part, _Lot],
    entry: Print,
    file: ProjectFile,
    makes: list[tuple[Name, float]],
) -> None:
    """Add what came out well."""
    if entry.result == Result.FAILED or (
        entry.result == Result.PARTIAL and not entry.failed_pieces
    ):
        return
    missing = Counter(piece["name"] for piece in entry.failed_pieces)
    good: list[tuple[Name, float]] = []
    for name, grams in makes:
        if missing[str(name)]:
            missing[str(name)] -= 1
        else:
            good.append((name, grams))
    whole = sum(grams for _name, grams in good)
    worth = _cost(entry)["total"] - (lost(entry) or 0)
    for name, grams in good:
        lot = lots[file.id if file.quantity else None, name]
        lot.count += 1
        lot.worth += worth * (grams / whole if whole else 1 / len(good))


def _wanted(takes: Counter[Part], lots: defaultdict[Part, _Lot], objects: int) -> Counter[Name]:
    """What is missing for so many objects, once each file gave what it made."""
    found: Counter[Name] = Counter()
    for part, count in takes.items():
        found[part[1]] += max(0, objects * count - lots[part].count)
    return found


def _enough(takes: Counter[Part], lots: defaultdict[Part, _Lot], objects: int) -> bool:
    wanted = _wanted(takes, lots, objects)
    return all(count <= lots[None, name].count for name, count in wanted.items())


def _left(takes: Counter[Part], lots: defaultdict[Part, _Lot], objects: int) -> float:
    """What the parts that wait for others are worth."""
    wanted = _wanted(takes, lots, objects)
    return sum(
        lot.take(lot.count - wanted[name])
        if file is None
        else lot.take(max(0, lot.count - objects * takes[file, name]))
        for (file, name), lot in lots.items()
    )


# Files that print again what another one makes


def settle(project: Project, file: ProjectFile) -> None:
    """Count a part once, when the objects of a file have just been read for the first time.

    Someone who prints alone what failed on a plate has one more file, and not one more part. Only
    when the names leave no doubt, and not in place of a number that someone chose.
    """
    mine = _objects(file)
    for other in project.files:
        theirs = _objects(other)
        if other is file or not other.quantity or not _tell(mine) or not _tell(theirs):
            continue
        if mine < theirs and file.quantity == 1:
            file.quantity = 0
        elif theirs < mine and other.quantity == 1:
            other.quantity = 0


def _objects(file: ProjectFile) -> Counter[str]:
    return Counter(name for name, _grams in _makes(file, None) if isinstance(name, str))


def _tell(names: Iterable[str]) -> bool:
    found = [name.casefold() for name in names]
    return bool(found) and all(recognition.tells(name) for name in found)
