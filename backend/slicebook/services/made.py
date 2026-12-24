"""What the prints of a project made: how many objects, and what one came to (docs/adr/0038, 0039).

An object is complete when each of its parts came out well once, from whichever print. What it came
to counts everything that was spent for it, what failed included. Good parts that still wait for
the others are left out: ten bodies and one pair of arms do not make one very expensive object.
"""

import uuid
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from slicebook.models import Print, Project, ProjectFile, Result
from slicebook.services import materials, recognition

type Plate = dict[str, Any]
# The name of an object, or the number of a plate whose objects are not told apart.
type Name = str | int
# What a piece counts as: itself, or one of those of a plate, of a file, that are worth each other.
type Kind = Name | tuple[uuid.UUID, int]
# A part, and the file that makes it. None for the files that the object is not made of: what they
# make takes the place of a part that failed.
type Part = tuple[uuid.UUID | None, Kind]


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

    def take(self, count: Fraction) -> float:
        """What some of them are worth."""
        return self.worth * float(count) / self.count if self.count else 0


@dataclass(frozen=True)
class _Piece:
    """What a good print gives: an object, or a plate whose objects are not told apart."""

    name: Name
    grams: float
    kind: Kind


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
    takes, kinds = _takes(project)
    priced = [entry for entry in project.prints if entry.cost]
    if not takes or not priced:
        return None
    currency = _cost(priced[-1])["currency"]
    files = {version.id: file for file in project.files for version in file.versions}
    lots: defaultdict[Part, _Lot] = defaultdict(_Lot)
    spent = 0.0
    for entry in priced:
        file = files.get(entry.version_id) if entry.version_id else None
        if file is None or _cost(entry)["currency"] != currency:
            continue
        pieces = list(_pieces(file, entry.plate))
        if not file.quantity and not any(piece.name in kinds for piece in pieces):
            # Another thing, such as a test.
            continue
        spent += _cost(entry)["total"]
        _stock(lots, entry, file, pieces, kinds)
    objects = _complete(takes, lots)
    if not objects:
        return Made(0, None, currency)
    return Made(objects, round((spent - _left(takes, lots, objects)) / objects, 2), currency)


def _cost(entry: Print) -> dict[str, Any]:
    return entry.cost or {}


def _takes(project: Project) -> tuple[Mapping[Part, Fraction], Mapping[Name, Kind]]:
    """What an object is made of, and what each name stands for in it."""
    parts: defaultdict[Part, Fraction] = defaultdict(Fraction)
    kinds: dict[Name, Kind] = {}
    for file in project.files:
        for piece in _pieces(file, None) if file.quantity else ():
            parts[file.id, piece.kind] += Fraction(file.quantity, file.yields)
            kinds.setdefault(piece.name, piece.kind)
    return parts, kinds


def _pieces(file: ProjectFile, number: int | None) -> Iterator[_Piece]:
    """What a good print of a file gives.

    An older version made the same parts of the object, maybe under other names.
    """
    plates = [(plate, _named(plate)) for plate in materials.sliced(file.shown.details)]
    # Ten figures may be ten times the same name, and each object then takes one. Or they are
    # "moon 1" to "moon 10": any of them makes an object, and only how many are good counts.
    names = Counter(name for _plate, named in plates for name, _grams in named)
    shared = all(count % file.yields == 0 for count in names.values())
    for plate, named in plates:
        if number not in {None, plate["number"]}:
            continue
        for name, grams in named:
            yield _Piece(name, grams, name if shared else (file.id, plate["number"]))
        if not named:
            yield _Piece(plate["number"], materials.weight(plate), plate["number"])


def _named(plate: Plate) -> list[tuple[str, float]]:
    """The objects of a plate and what they weigh, when all of them have a name."""
    pieces = plate.get("pieces") or []
    told = all(piece["name"] for piece in pieces)
    return [(piece["name"], piece["grams"] or 0) for piece in pieces] if told else []


def _stock(
    lots: defaultdict[Part, _Lot],
    entry: Print,
    file: ProjectFile,
    pieces: list[_Piece],
    kinds: Mapping[Name, Kind],
) -> None:
    """Add what came out well."""
    if entry.result == Result.FAILED or (
        entry.result == Result.PARTIAL and not entry.failed_pieces
    ):
        return
    missing = Counter(piece["name"] for piece in entry.failed_pieces)
    good: list[_Piece] = []
    for piece in pieces:
        if missing[str(piece.name)]:
            missing[str(piece.name)] -= 1
        else:
            good.append(piece)
    whole = sum(piece.grams for piece in good)
    worth = _cost(entry)["total"] - (lost(entry) or 0)
    for piece in good:
        part = (file.id, piece.kind) if file.quantity else (None, kinds.get(piece.name, piece.name))
        lot = lots[part]
        lot.count += 1
        lot.worth += worth * (piece.grams / whole if whole else 1 / len(good))


def _complete(takes: Mapping[Part, Fraction], lots: defaultdict[Part, _Lot]) -> int:
    """How many objects have all their parts. A plate may make hundreds: not one by one."""
    most = 1
    while _enough(takes, lots, most):
        most *= 2
    return bisect_left(range(most), True, key=lambda count: not _enough(takes, lots, count)) - 1


def _wanted(
    takes: Mapping[Part, Fraction], lots: defaultdict[Part, _Lot], objects: int
) -> defaultdict[Kind, Fraction]:
    """What is missing for so many objects, once each file gave what it made."""
    found: defaultdict[Kind, Fraction] = defaultdict(Fraction)
    for part, count in takes.items():
        found[part[1]] += max(Fraction(0), objects * count - lots[part].count)
    return found


def _enough(takes: Mapping[Part, Fraction], lots: defaultdict[Part, _Lot], objects: int) -> bool:
    wanted = _wanted(takes, lots, objects)
    return all(count <= lots[None, kind].count for kind, count in wanted.items())


def _left(takes: Mapping[Part, Fraction], lots: defaultdict[Part, _Lot], objects: int) -> float:
    """What the parts that wait for others are worth."""
    wanted = _wanted(takes, lots, objects)
    return sum(
        lot.take(lot.count - wanted[kind])
        if file is None
        else lot.take(max(Fraction(0), lot.count - objects * takes[file, kind]))
        for (file, kind), lot in lots.items()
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
        if mine < theirs and _untouched(file):
            file.quantity = 0
        elif theirs < mine and _untouched(other):
            other.quantity = 0


def _untouched(file: ProjectFile) -> bool:
    return file.quantity == file.yields == 1


def _objects(file: ProjectFile) -> Counter[str]:
    return Counter(piece.name for piece in _pieces(file, None) if isinstance(piece.name, str))


def _tell(names: Iterable[str]) -> bool:
    found = [name.casefold() for name in names]
    return bool(found) and all(recognition.tells(name) for name in found)
