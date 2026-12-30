"""What the prints of a project made: how many objects, and what one came to.

See docs/adr/0038, 0039 and 0041.

An object is complete when each of its parts came out well once, from whichever print. What it came
to counts everything that was spent for it, what failed included. Good parts that still wait for
the others are left out: ten bodies and one pair of arms do not make one very expensive object.
"""

import uuid
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from typing import Any

from slicebook.metadata.pieces import named
from slicebook.metadata.values import sane
from slicebook.models import FileVersion, Print, Project, ProjectFile, Result
from slicebook.services import materials, recognition

type Plate = dict[str, Any]
# What a piece counts as: its name, or a plate of a file. Those of that plate are worth each other,
# or are not told apart.
type Kind = str | tuple[uuid.UUID, int]
# A part, and the file that makes it. None for the files that the object is not made of: what they
# make takes the place of a part that failed.
type Part = tuple[uuid.UUID | None, Kind]


@dataclass(frozen=True)
class Missing:
    """A part that no print made yet: its name, or else its file and its plate."""

    name: str | None
    file: str
    # Only when the file has several.
    plate: int | None


@dataclass(frozen=True)
class Made:
    """The complete objects, whether their prints have a cost or not."""

    objects: int
    # What one came to, with the prints that have a cost. None when they do not make a whole one.
    each: float | None
    currency: str
    # What the first object waits for. Empty once there is one.
    missing: list[Missing]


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

    # Nothing for a plate.
    name: str
    grams: float
    kind: Kind


@dataclass(frozen=True)
class _Given:
    """A print that was for the object, and what came out well."""

    entry: Print
    good: list[tuple[Part, _Piece]]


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
    takes, known = _takes(project)
    costs = [entry.cost for entry in project.prints if entry.cost]
    if not takes or not costs:
        return None
    # The one of today: amounts of two currencies do not add up.
    currency = costs[-1]["currency"]
    given = list(_given(project, known))
    lots = _lots(given)
    objects = _complete(takes, lots)
    priced = [one for one in given if _cost(one.entry).get("currency") == currency]
    missing = [] if objects else list(_missing(project, takes, lots))
    return Made(objects, _each(takes, priced), currency, missing)


def _cost(entry: Print) -> dict[str, Any]:
    return entry.cost or {}


def _each(takes: Mapping[Part, Fraction], given: Sequence[_Given]) -> float | None:
    lots = _lots(given)
    objects = _complete(takes, lots)
    if not objects:
        return None
    spent = sum(_cost(one.entry)["total"] for one in given)
    return round((spent - _left(takes, lots, objects)) / objects, 2)


def _takes(project: Project) -> tuple[Mapping[Part, Fraction], Mapping[str, _Piece]]:
    """What an object is made of, and the part that each name stands for."""
    parts: defaultdict[Part, Fraction] = defaultdict(Fraction)
    known: dict[str, _Piece] = {}
    for file in project.files:
        for piece in _pieces(file, None) if file.quantity else ():
            parts[file.id, piece.kind] += Fraction(file.quantity, file.yields)
            if piece.name:
                known.setdefault(piece.name.casefold(), piece)
    return parts, known


def _pieces(file: ProjectFile, number: int | None) -> Iterator[_Piece]:
    """What a good print of a sliced file gives.

    An older version made the same parts of the object, maybe under other names.
    """
    plates = [(plate, _named(plate)) for plate in materials.sliced(file.shown.details)]
    # Ten figures may be ten times the same name, and each object then takes one. Or they are
    # "moon 1" to "moon 10": any of them makes an object, and only how many are good counts.
    names = Counter(name for _plate, objects in plates for name, _grams in objects)
    shared = all(count % file.yields == 0 for count in names.values())
    for plate, objects in plates:
        if number not in {None, plate["number"]}:
            continue
        whole = (file.id, plate["number"])
        for name, grams in objects:
            yield _Piece(name, grams, name if shared else whole)
        if not objects:
            yield _Piece("", materials.weight(plate), whole)


def _named(plate: Plate) -> list[tuple[str, float]]:
    """The objects of a plate and what they weigh, when all of them have a name."""
    pieces = plate.get("pieces") or []
    told = all(piece["name"] for piece in pieces)
    return [(piece["name"], sane(piece["grams"]) or 0) for piece in pieces] if told else []


def _given(project: Project, known: Mapping[str, _Piece]) -> Iterator[_Given]:
    """The prints that were for the object, the first one first. Others are tests, for instance."""
    files = {version.id: (file, version) for file in project.files for version in file.versions}
    # What failed and was not printed again yet.
    due: Counter[Kind] = Counter()

    # Once each: many prints are of the same plate, and a file may say a lot.
    @cache
    def made_by(file: ProjectFile, plate: int | None) -> list[_Piece]:
        return list(_pieces(file, plate))

    for entry in project.prints:
        if entry.version_id is None or entry.version_id not in files:
            continue
        file, version = files[entry.version_id]
        pieces = made_by(file, entry.plate)
        own = bool(pieces and file.quantity)
        pieces = pieces or _again(entry, file, version, known, due)
        if not own and not any(piece.name.casefold() in known for piece in pieces):
            continue
        good: list[tuple[Part, _Piece]] = []
        for piece in _good(entry, pieces):
            same = None if own else known.get(piece.name.casefold())
            good.append(((file.id if own else None, same.kind if same else piece.kind), piece))
            if same and due[same.kind]:
                due[same.kind] -= 1
        for failed in entry.failed_pieces:
            if same := known.get(failed["name"].casefold()):
                due[same.kind] += 1
        yield _Given(entry, good)


def _again(
    entry: Print,
    file: ProjectFile,
    version: FileVersion,
    known: Mapping[str, _Piece],
    due: Counter[Kind],
) -> list[_Piece]:
    """What a print of a file that is not sliced made of the object: a mesh, or a project.

    A project names the objects of a plate, and not those that were left out before slicing. After
    a part failed, people print this one again. What the print weighs tells whether it was that
    part or all of them.
    """
    plates = [
        plate
        for plate in (version.details or {}).get("plates", [])
        if entry.plate in {None, plate["number"]}
    ]
    names = [name for plate in plates for name in plate["objects"]] or [file.name]
    whole = [known[key] for name in names if (key := named(name).casefold()) in known]
    left = due.copy()
    wanted: list[_Piece] = []
    for piece in whole:
        if left[piece.kind]:
            left[piece.kind] -= 1
            wanted.append(piece)
    least, most = (sum(piece.grams for piece in some) for some in (wanted, whole))
    if entry.result != Result.SUCCESS or len(whole) == 1 or not (entry.grams and most):
        # The weight of a print that stopped says nothing.
        return wanted or whole
    # Settings change a weight, but not by half of what was left out.
    return whole if entry.grams > (least + most) / 2 else wanted


def _good(entry: Print, pieces: Iterable[_Piece]) -> list[_Piece]:
    """What came out well."""
    if entry.result == Result.FAILED or (
        entry.result == Result.PARTIAL and not entry.failed_pieces
    ):
        return []
    failed = Counter(piece["name"] for piece in entry.failed_pieces)
    good: list[_Piece] = []
    for piece in pieces:
        if piece.name and failed[piece.name]:
            failed[piece.name] -= 1
        else:
            good.append(piece)
    # What failed is on a plate whose objects are not told apart: nobody knows what it still gives.
    return [piece for piece in good if piece.name] if failed.total() else good


def _lots(given: Iterable[_Given]) -> defaultdict[Part, _Lot]:
    """How many of each part there are, and what they are worth."""
    lots: defaultdict[Part, _Lot] = defaultdict(_Lot)
    for one in given:
        worth = _cost(one.entry).get("total", 0) - (lost(one.entry) or 0)
        whole = sum(piece.grams for _part, piece in one.good)
        for part, piece in one.good:
            lots[part].count += 1
            lots[part].worth += worth * (piece.grams / whole if whole else 1 / len(one.good))
    return lots


def _missing(
    project: Project, takes: Mapping[Part, Fraction], lots: defaultdict[Part, _Lot]
) -> Iterator[Missing]:
    """What a first object still needs, in the order of the files."""
    files: dict[uuid.UUID | None, ProjectFile] = {file.id: file for file in project.files}
    several = {file.id: len(materials.sliced(file.shown.details)) > 1 for file in project.files}
    spare = {kind: Fraction(lot.count) for (file_id, kind), lot in lots.items() if file_id is None}
    for part, count in takes.items():
        file_id, kind = part
        lacks = count - lots[part].count
        if lacks <= 0:
            continue
        spare[kind] = spare.get(kind, Fraction(0)) - lacks
        if spare[kind] >= 0:
            continue
        file = files[file_id]
        if isinstance(kind, str):
            yield Missing(kind, file.name, None)
        else:
            yield Missing(None, file.name, kind[1] if several[kind[0]] else None)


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


# Files that make what another one makes


def settle(project: Project, file: ProjectFile) -> None:
    """Count a part once, when the objects of a file have just been read for the first time.

    Someone who prints alone what failed on a plate has one more file, and not one more part. The
    same goes for whoever slices one plate for two printers (docs/adr/0041). Only when the names
    leave no doubt, and not in place of a number that someone chose.
    """
    mine = _objects(file)
    for other in project.files:
        if not file.quantity:
            # Another one stands for it: it takes the place of nothing.
            return
        theirs = _objects(other)
        if other is file or not other.quantity or not _tell(mine) or not _tell(theirs):
            continue
        if mine < theirs and _untouched(file):
            file.quantity = 0
        elif theirs < mine and _untouched(other):
            other.quantity = 0
        elif mine == theirs and _for_two_printers(file, other):
            # Files that come together are read from the last one: the first one stays, whichever
            # was read before.
            first, last = sorted((file, other), key=lambda one: one.id)
            for one in (last, first):
                if _untouched(one):
                    one.quantity = 0
                    break


def _for_two_printers(one: ProjectFile, other: ProjectFile) -> bool:
    """For the same one, it may be another try, or really twice the same part."""
    names = {_printer(one), _printer(other)}
    return len(names) > 1 and "" not in names


def _printer(file: ProjectFile) -> str:
    """The one that a file is sliced for. Nothing when it does not say."""
    name = (file.shown.details or {}).get("printer") or ""
    return " ".join(name.split()).casefold()


def _untouched(file: ProjectFile) -> bool:
    return file.quantity == file.yields == 1


def _objects(file: ProjectFile) -> Counter[str]:
    return Counter(piece.name for piece in _pieces(file, None) if piece.name)


def _tell(names: Iterable[str]) -> bool:
    found = [name.casefold() for name in names]
    return bool(found) and all(recognition.tells(name) for name in found)
