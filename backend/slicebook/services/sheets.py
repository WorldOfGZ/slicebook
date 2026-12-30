"""What is left to print and to buy for some objects of a project (docs/adr/0049).

The sheet is the parts list, so many times, with a box for each print and for each article. It holds
what was ticked, and nothing of who did. A good print of the journal ticks a box by itself.

What someone has is a number and not a mark: eight screws are enough for two objects, and not for
three. Going from two to three and back then changes nothing.
"""

import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from fractions import Fraction
from functools import cache
from math import ceil
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import (
    FileRole,
    FileVersion,
    Hardware,
    Print,
    Project,
    ProjectFile,
    Result,
    Sheet,
)
from slicebook.models.base import utc_now
from slicebook.services import changes, instance, materials, recognition

# As many objects as one sheet may be for.
MOST = 99
# The browser gives the date of a print to the minute.
_MINUTE = timedelta(minutes=1)

# A file to print, or one of its plates when it has several.
type _Line = tuple[ProjectFile, int | None]


@dataclass(frozen=True)
class Part:
    """A plate to print, and how many times."""

    file: ProjectFile
    version: FileVersion
    # When the file has several.
    plate: int | None
    needed: int
    # The boxes that are ticked, from 1.
    ticked: list[int]
    # How many of them the journal ticked.
    noted: int

    @property
    def key(self) -> str:
        """What its boxes are kept under. A new version of the file goes on with them."""
        return _key(self.file.id, self.plate)


@dataclass(frozen=True)
class Bought:
    """An article, and how many it takes for all the objects."""

    line: Hardware
    needed: int
    have: int


@dataclass(frozen=True)
class Found:
    """The sheet of a project."""

    objects: int
    parts: list[Part]
    articles: list[Bought]
    # In grams, by the name that the interface gives to each one.
    filaments: dict[str, float]


def of(db: Session, project: Project) -> Found:
    """The sheet as it is now. A project always has one: at first, for a single object."""
    sheet = _known(db, project) or Sheet(objects=1, prints={}, articles={}, filaments={})
    return Found(
        objects=sheet.objects,
        parts=_parts(db, project, sheet),
        articles=[
            Bought(line, line.quantity * sheet.objects, sheet.articles.get(str(line.article_id), 0))
            for line in project.hardware
        ],
        filaments=dict(sheet.filaments),
    )


# What is to be printed


def _key(file_id: uuid.UUID, plate: int | None) -> str:
    return f"{file_id}/{plate}" if plate else str(file_id)


def _plates(version: FileVersion) -> list[dict[str, Any]]:
    return (version.details or {}).get("plates", [])


def _is_sliced(file: ProjectFile) -> bool:
    return file.role == FileRole.SLICED or bool(materials.sliced(file.shown.details))


def _objects(plates: Iterable[Mapping[str, Any]]) -> Counter[str]:
    """The objects of some plates, as far as they have a name."""
    names = (
        name
        for plate in plates
        for name in plate["objects"] or [one["name"] for one in plate.get("pieces") or ()]
    )
    return Counter(recognition.core(name) for name in names if name)


def _names(file: ProjectFile, plates: Iterable[Mapping[str, Any]]) -> Counter[str]:
    """What comes out of a print: the objects of its plates, or else what the file is called."""
    return _objects(plates) or Counter([recognition.core(file.name)])


def _printed(project: Project) -> list[ProjectFile]:
    """The files to print for an object: what is sliced, then what nobody sliced yet.

    A mesh is there until something sliced stands for it, because it was made from it, or because
    it has its name or the one of an object on its plates.
    """
    counted = [file for file in project.files if file.quantity]
    sliced = [file for file in counted if _is_sliced(file)]
    origins = {one for file in sliced for version in file.versions for one in version.sources}
    made = {recognition.core(file.name) for file in sliced}
    for file in sliced:
        made.update(_names(file, _plates(file.shown)))
    left: list[ProjectFile] = []
    meshes = [file for file in counted if file.role == FileRole.MESH and file not in sliced]
    # The project of a slicer stands for the meshes that it holds.
    for file in sorted(meshes, key=lambda one: -_objects(_plates(one.shown)).total()):
        names = set(_names(file, _plates(file.shown)))
        known = recognition.core(file.name) in made or names <= made
        if not known and not any(str(version.id) in origins for version in file.versions):
            left.append(file)
            made |= names
    return [*sliced, *(file for file in meshes if file in left)]


def _to_print(project: Project) -> Iterator[_Line]:
    """Each file, or each of its plates when it has several: a printer gets them one by one."""
    for file in _printed(project):
        plates = _plates(file.shown)
        if len(plates) <= 1:
            yield file, None
            continue
        # In a file that is sliced, some plates may not be. In one that is not, some are empty.
        full = [plate for plate in plates if plate["objects"]]
        for plate in materials.sliced(file.shown.details) or full or plates:
            yield file, plate["number"]


def _parts(db: Session, project: Project, sheet: Sheet) -> list[Part]:
    wanted = list(_to_print(project))
    noted = _noted(project, sheet, wanted) if instance.read(db).print_journal else {}
    parts: list[Part] = []
    for file, plate in wanted:
        kept = sheet.prints.get(key := _key(file.id, plate), {})
        needed = ceil(Fraction(sheet.objects * file.quantity, file.yields))
        left_out = set(kept.get("left_out", ()))
        counting = [one for one in noted.get(key, ()) if one not in left_out]
        ticked = _boxes(needed, kept.get("boxes", ()), len(counting))
        parts.append(Part(file, file.shown, plate, needed, ticked, min(len(counting), len(ticked))))
    return parts


def _boxes(needed: int, by_hand: Sequence[int], noted: int) -> list[int]:
    """The boxes that are ticked.

    A print that someone ticked and then wrote down is one print: both do not add up. What does not
    have its own box, or not any more, takes the first free one.
    """
    own = [box for box in by_hand if box <= needed]
    free = [box for box in range(1, needed + 1) if box not in own]
    return sorted([*own, *free[: max(len(by_hand), noted) - len(own)]])


def _noted(project: Project, sheet: Sheet, wanted: Sequence[_Line]) -> Mapping[str, list[str]]:
    """The good prints of the journal for each line, the first one first."""
    versions = {one.id: (file, one) for file in project.files for one in file.versions}
    line_of = _finder(wanted)
    found: defaultdict[str, list[str]] = defaultdict(list)
    for entry in project.prints:
        if entry.result != Result.SUCCESS or entry.version_id not in versions:
            continue
        if sheet.since and not _is_after(entry, sheet):
            continue
        if line := line_of(*versions[entry.version_id], entry.plate):
            found[_key(line[0].id, line[1])].append(str(entry.id))
    return found


def _is_after(entry: Print, sheet: Sheet) -> bool:
    """Whether a print was made, and written down, since everything was unticked."""
    since = sheet.since
    return since is None or (entry.created_at > since and entry.printed_at > since - _MINUTE)


def _finder(
    wanted: Sequence[_Line],
) -> Callable[[ProjectFile, FileVersion, int | None], _Line | None]:
    """What tells the line that the print of a plate is for.

    A project may have hundreds of prints and of plates: what a line makes is worked out once.
    """
    lines: defaultdict[uuid.UUID, dict[int | None, _Line]] = defaultdict(dict)
    for line in wanted:
        lines[line[0].id].setdefault(line[1], line)

    @cache
    def makers() -> dict[frozenset[tuple[str, int]], _Line]:
        found: dict[frozenset[tuple[str, int]], _Line] = {}
        for own in lines.values():
            for plate, line in own.items():
                found.setdefault(_makes(line[0], line[0].shown, plate), line)
        return found

    @cache
    def line_of(file: ProjectFile, version: FileVersion, plate: int | None) -> _Line | None:
        if own := lines.get(file.id):
            # Among several plates, only when the print says which one.
            return own.get(None) or own.get(plate)
        # The same plate for another printer, or the project it was sliced from, makes the same.
        names = _makes(file, version, plate)
        return makers().get(names) if all(recognition.tells(one) for one, _count in names) else None

    return line_of


def _makes(
    file: ProjectFile, version: FileVersion, plate: int | None
) -> frozenset[tuple[str, int]]:
    """The names of what a plate makes, or the whole file, and how many times each."""
    plates = [one for one in _plates(version) if plate in {None, one["number"]}]
    return frozenset(_names(file, plates).items())


# Changing it


def _known(db: Session, project: Project) -> Sheet | None:
    return db.scalar(select(Sheet).where(Sheet.project_id == project.id))


@contextmanager
def _to(db: Session, project_id: uuid.UUID) -> Iterator[tuple[Project, Sheet]]:
    """Change what is ticked. The project itself does not change: it keeps its place in lists."""
    with changes.alone(db, project_id) as project:
        sheet = _known(db, project)
        if sheet is None:
            sheet = Sheet(project_id=project.id, objects=1, prints={}, articles={}, filaments={})
            db.add(sheet)
        yield project, sheet
        db.commit()


def count(db: Session, project_id: uuid.UUID, objects: int) -> None:
    """Say how many objects it is for. What is printed and what one has stays."""
    with _to(db, project_id) as (_project, sheet):
        sheet.objects = objects


def tick(  # noqa: PLR0913, PLR0917 - which box, and what becomes of it
    db: Session, project_id: uuid.UUID, file_id: uuid.UUID, plate: int | None, box: int, done: bool
) -> None:
    """Tick the box of a print, or untick it."""
    with _to(db, project_id) as (project, sheet):
        parts = {one.key: one for one in _parts(db, project, sheet)}
        part = parts.get(_key(file_id, plate))
        if part is None or box > part.needed:
            raise AppError(ErrorCode.NOT_FOUND, "Unknown box", 404)
        boxes = {*part.ticked, box} if done else {*part.ticked} - {box}
        left_out = sheet.prints.get(part.key, {}).get("left_out", [])
        noted = _noted(project, sheet, list(_to_print(project))).get(part.key, [])
        counting = [one for one in noted if one not in left_out]
        # The journal would tick it again at once.
        left_out = [*left_out, *counting[len(boxes) :]]
        kept = {"boxes": sorted(boxes), "left_out": left_out}
        sheet.prints = {**sheet.prints, part.key: kept}


def have(db: Session, project_id: uuid.UUID, hardware_id: uuid.UUID, number: int) -> None:
    """Say how many of an article one has."""
    with _to(db, project_id) as (project, sheet):
        article = str(changes.child(project.hardware, hardware_id).article_id)
        sheet.articles = _with(sheet.articles, article, number)


def have_filament(db: Session, project_id: uuid.UUID, name: str, grams: float) -> None:
    """Say how much one has of a filament that the spools lack."""
    with _to(db, project_id) as (_project, sheet):
        sheet.filaments = _with(sheet.filaments, name, grams)


def _with[T: (int, float)](known: Mapping[str, T], name: str, number: T) -> dict[str, T]:
    return {key: one for key, one in {**known, name: number}.items() if one}


def clear(db: Session, project_id: uuid.UUID) -> None:
    """Untick everything, to make other objects. The journal stays, and does not count for them."""
    with _to(db, project_id) as (_project, sheet):
        sheet.since = utc_now()
        sheet.prints, sheet.articles, sheet.filaments = {}, {}, {}
