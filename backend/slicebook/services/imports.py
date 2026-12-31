"""Turning the folders that people already have into projects.

Folders wait in ``/library/_import``, put there by hand. Each one becomes a project, once someone
has checked the proposal. Files are copied, and the originals only go away when that was asked.
A folder that Slicebook exported comes back with its history.
"""

import os
import re
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from threading import Lock, Thread
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)
from sqlalchemy.orm import Session

from slicebook.core import untrusted
from slicebook.core.database import open_database
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger
from slicebook.integrations.contract import Finish
from slicebook.models import (
    CENTRED,
    ArticleShape,
    Cause,
    FileRole,
    FileVersion,
    Project,
    ProjectLink,
    ProjectStatus,
    Result,
    User,
)
from slicebook.schemas.shapes import Side
from slicebook.services import articles, changes, files, notes, photos, prints, projects, spools
from slicebook.storage import disk, library, names

logger = get_logger(__name__)

FOLDER = "_import"
# Files of one project. Those past it stay in the folder, and people are told how many.
_MOST = 5000
_NOTES = {".md", ".txt"}
_PHOTOS = {".jpg", ".jpeg", ".png", ".webp"}
_LONGEST_NOTE = 200_000
# In bytes. The history of hundreds of versions, with all that their slicers said, takes a few MB.
_LONGEST_HISTORY = 20 * 1024 * 1024
_IGNORED = {"thumbs.db", "desktop.ini"}
# "arm_v2", "arm v3", "arm-version 4": what people write when they have no versions.
_NUMBERED = re.compile(r"^(?P<base>.*[^ _.-])[ _.-]+(?:v|version ?)(?P<number>\d{1,3})$", re.I)
_OURS = re.compile(r"^v(?P<number>\d{3,})_")


class State(StrEnum):
    """How far an import is."""

    WAITING = "waiting"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


@dataclass
class Job:
    """An import that was asked for. Kept in memory: after a restart, the folder is still there."""

    state: State = State.WAITING
    done: int = 0
    total: int = 0
    project_id: uuid.UUID | None = None
    # Files that were left where they are.
    left: list[str] = field(default_factory=list)
    # Versions that are not what the export says: they came all the same.
    changed: list[str] = field(default_factory=list)
    # How many files were past the most that one project takes.
    beyond: int = 0
    error: ErrorCode | None = None


@dataclass
class _Copy:
    path: Path
    comment: str = ""
    sent_as: str | None = None
    number: int | None = None
    created_at: datetime | None = None
    # What an export says of its content.
    sha256: str | None = None


@dataclass
class _Plan:
    files: dict[str, list[_Copy]] = field(default_factory=dict)
    notes: list[tuple[str, Path]] = field(default_factory=list)
    photos: list[tuple[str, Path, int]] = field(default_factory=list)
    # What an export names, and that is not in the folder.
    missing: list[str] = field(default_factory=list)
    # How many files are past the most that one project takes.
    beyond: int = 0
    given: names.Given = field(default_factory=names.Given)
    manifest: _Manifest | None = None
    # Exported by a newer Slicebook, which writes things that would be lost here.
    newer: bool = False

    @property
    def paths(self) -> Iterator[Path]:
        """Every file it takes."""
        for copies in self.files.values():
            yield from (copy.path for copy in copies)
        yield from (path for _title, path in self.notes)
        yield from (path for _caption, path, _framing in self.photos)


@dataclass(frozen=True)
class Candidate:
    """A folder that can become a project."""

    name: str
    title: str
    files: dict[str, int]
    notes: int
    photos: int
    size: int
    # Exported by Slicebook, with its history.
    exported: bool
    # What the export names, and that is not there.
    missing: list[str]
    job: Job | None
    # By a newer one: it waits until this one is updated.
    newer: bool = False
    # How many files would stay in the folder.
    beyond: int = 0


_UNDER_WAY = {State.WAITING, State.RUNNING}
_jobs: dict[str, Job] = {}
_one_by_one = Lock()


# What an export says. Lenient: a missing piece must not lose the rest.


class _Known(BaseModel):
    model_config = ConfigDict(extra="ignore")


def _first(most: int) -> BeforeValidator:
    """The start of a list. Nobody has so many: what comes after is there to keep a server busy."""
    return BeforeValidator(lambda value: value[:most] if isinstance(value, list) else value)


type _Text = Annotated[str, StringConstraints(max_length=5000)]
type _Name = Annotated[str, StringConstraints(min_length=1, max_length=255)]
# Of a version. The database has a limit too, that would only be met halfway.
type _Number = Annotated[int, Field(ge=0, le=1_000_000)]


def _plausible(moment: datetime) -> datetime:
    """A date that everyone's statistics can start from, or end with."""
    known = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    return min(max(known, prints.EARLIEST), prints.LATEST)


type _Moment = Annotated[datetime, AfterValidator(_plausible)]


class _Source(_Known):
    name: _Name
    number: _Number


class _Version(_Known):
    number: _Number
    file: _Name
    comment: _Text = ""
    sent_as: _Name | None = None
    side: Side = 0
    created_at: _Moment | None = None
    sha256: str | None = None
    sources: Annotated[list[_Source], _first(200)] = []


class _File(_Known):
    name: _Name
    role: FileRole | None = None
    color: str | None = None
    good: _Number | None = None
    quantity: Annotated[int, Field(ge=0, le=999)] = 1
    yields: Annotated[int, Field(ge=1, le=999)] = 1
    versions: list[_Version] = []


class _Document(_Known):
    title: Annotated[str, StringConstraints(max_length=120)] = ""
    caption: Annotated[str, StringConstraints(max_length=200)] = ""
    framing: Annotated[int, Field(ge=0, le=100)] = CENTRED
    file: _Name


class _Link(_Known):
    title: Annotated[str, StringConstraints(max_length=120)]
    url: Annotated[str, StringConstraints(max_length=2000, pattern=r"^https?://\S+$")]


class _Hardware(_Known):
    name: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    quantity: Annotated[int, Field(ge=1, le=articles.MOST)] = 1
    # Of one until v0.4, which wrote nothing else.
    price: Annotated[float, Field(ge=0, le=100_000)] | None = None
    pack: Annotated[int, Field(ge=1, le=100_000)] = 1
    reference: Annotated[str, StringConstraints(max_length=80)] = ""
    link: Annotated[str, StringConstraints(max_length=2000, pattern=r"^(https?://\S+)?$")] = ""
    category: Annotated[str, StringConstraints(max_length=60)] = ""
    shape: ArticleShape | None = None


type _Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-f]{6}$")]


class _Look(_Known):
    colors: Annotated[list[_Color], Field(max_length=20)] = []
    side_by_side: bool = False
    finishes: Annotated[list[Finish], Field(max_length=len(Finish))] = []


class _Spool(_Known):
    name: Annotated[str, StringConstraints(max_length=200)]
    material: Annotated[str, StringConstraints(max_length=100)] | None = None
    color: _Color | None = None
    look: _Look | None = None
    grams: Annotated[float, Field(gt=0, le=100_000)]


type _Amount = Annotated[float, Field(ge=0, le=1e9)]


class _Sale(_Known):
    price: _Amount
    before_tax: _Amount
    margin: _Amount
    tax: _Amount


class _FilamentCost(_Known):
    name: Annotated[str, StringConstraints(max_length=200)] | None = None
    material: Annotated[str, StringConstraints(max_length=100)] | None = None
    color: _Color | None = None
    look: _Look | None = None
    grams: _Amount
    price_per_kg: _Amount
    price: _Amount
    price_of: Literal["spool", "spools", "material", "usual"]
    zero_price: bool = False


class _Cost(_Known):
    total: _Amount
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    parts: Annotated[dict[_Name, _Amount], Field(max_length=50)] = {}
    basis: Annotated[dict[_Name, _Amount], Field(max_length=50)] = {}
    sale: _Sale | None = None
    filaments: Annotated[list[_FilamentCost], _first(100)] = []
    printer: Annotated[str, StringConstraints(max_length=100)] | None = None

    @model_validator(mode="after")
    def _margin_apart(self) -> Self:
        """Until v0.2, the margin was one of the costs (docs/adr/0025)."""
        margin = self.parts.pop("margin", None)
        if margin is not None:
            price = self.total
            self.sale = _Sale(price=price, before_tax=price, margin=margin, tax=0)
            self.total = max(0, round(price - margin, 2))
        return self


class _FailedPiece(_Known):
    label: Annotated[str, StringConstraints(max_length=200)]
    name: Annotated[str, StringConstraints(max_length=100)] = ""


def _within(most: float) -> BeforeValidator:
    """The limits of the API. Out of them, a number says nothing, and the rest of the print does."""

    def look(value: object) -> object:
        return value if not isinstance(value, (int, float)) or 0 < value <= most else None

    return BeforeValidator(look)


type _Plate = Annotated[int | None, _within(1000)]
type _Seconds = Annotated[int | None, _within(10_000_000)]
type _Grams = Annotated[float | None, _within(100_000)]


class _Print(_Known):
    printed_at: _Moment
    result: Result
    cause: Cause | None = None
    file: str | None = None
    number: _Number | None = None
    plate: _Plate = None
    printer: Annotated[str, StringConstraints(max_length=100)] = ""
    seconds: _Seconds = None
    grams: _Grams = None
    failed_pieces: Annotated[list[_FailedPiece], _first(200)] = []
    lost: _Amount | None = None
    notes: _Text = ""
    spools: Annotated[list[_Spool], _first(100)] = []
    cost: _Cost | None = None
    photos: Annotated[list[str], _first(200)] = []


class _Cover(_Known):
    file: str | None = None
    photo: str | None = None


class _Manifest(_Known):
    format: int
    title: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    description: _Text = ""
    status: ProjectStatus = ProjectStatus.ACTIVE
    tags: Annotated[list[Annotated[str, StringConstraints(max_length=40)]], _first(20)] = []
    designer: Annotated[str, StringConstraints(max_length=120)] = ""
    license: Annotated[str, StringConstraints(max_length=80)] = ""
    origin: Annotated[str, StringConstraints(max_length=2000, pattern=r"^(https?://\S+)?$")] = ""
    cover: _Cover | None = None
    files: list[_File] = []
    notes: list[_Document] = []
    photos: list[_Document] = []
    links: Annotated[list[_Link], _first(500)] = []
    hardware: Annotated[list[_Hardware], _first(500)] = []
    prints: Annotated[list[_Print], _first(5000)] = []


# Looking at what waits


def look() -> list[Candidate]:
    """The folders that wait, with what they would become."""
    root = library.locate(FOLDER)
    with disk.reported():
        if not root.is_dir():
            return []
        folders = sorted(path for path in root.iterdir() if _plain_folder(path))
        return [found for path in folders if (found := _glimpse(path))]


def _plain_folder(path: Path) -> bool:
    return (
        path.is_dir()
        and not path.is_symlink()
        and not path.name.startswith(".")
        # A name that this system cannot read is not one that a browser could show, or ask for.
        and _readable(path.name) == path.name
    )


def _readable(name: str) -> str:
    return name.encode(errors="replace").decode()


def _glimpse(folder: Path) -> Candidate | None:
    """A folder that may be going away: people tidy, and an import removes what it took."""
    # As it was before the folder is read. Once it is over nobody asks again, so what is told with
    # it must be what it left.
    known = _jobs.get(folder.name)
    job = replace(known) if known else None
    under_way = job is not None and job.state in _UNDER_WAY
    try:
        found = _describe(folder, job)
    except OSError as exc:
        if under_way:
            return Candidate(
                folder.name, _title(folder.name), {}, 0, 0, 0, exported=False, missing=[], job=job
            )
        if isinstance(exc, FileNotFoundError):
            return None
        raise
    # One that is gone reads as an empty one.
    return found if under_way or folder.is_dir() else None


def _describe(folder: Path, job: Job | None) -> Candidate:
    plan = _plan(folder)
    return Candidate(
        name=folder.name,
        title=plan.manifest.title if plan.manifest else _title(folder.name),
        files={name: len(copies) for name, copies in plan.files.items()},
        notes=len(plan.notes),
        photos=len(plan.photos),
        size=sum(path.stat().st_size for path in plan.paths),
        exported=plan.newer or plan.manifest is not None,
        missing=plan.missing,
        job=job,
        newer=plan.newer,
        beyond=plan.beyond,
    )


def _title(name: str) -> str:
    """ "support_camera" is better read as "support camera"."""
    return " ".join(re.sub(r"[_-]+", " ", name).split())[:120] or name[:120]


def _plan(folder: Path) -> _Plan:
    about = _about(folder)
    # Before anything else is read: what is new may be anywhere in it.
    if _format(about) > changes.FORMAT:
        return _Plan(newer=True)
    try:
        return _exported(folder, _Manifest.model_validate(about))
    except ValidationError:
        return _guessed(folder)


def _about(folder: Path) -> Any:
    path = folder / library.MANIFEST
    if not path.is_file() or path.is_symlink():
        return None
    if path.stat().st_size > _LONGEST_HISTORY:
        logger.warning("the history of a folder is too long to be read")
        return None
    try:
        return untrusted.loads(path.read_bytes())
    except ValueError:
        return None


def _format(about: Any) -> int:
    number = about.get("format") if isinstance(about, dict) else None
    return number if isinstance(number, int) else 0


def _exported(folder: Path, manifest: _Manifest) -> _Plan:
    plan = _Plan(manifest=manifest)
    root, count, taken = folder.resolve(), 0, set[Path]()

    def inside(*parts: str) -> Path | None:
        """A file that the manifest names, if it is really in the folder. Each one is taken once."""
        nonlocal count
        count += 1
        if count > _MOST:
            plan.beyond += 1
            return None
        path = folder.joinpath(*parts)
        real = path.resolve()
        if path.is_file() and real.is_relative_to(root):
            if real in taken:
                return None
            taken.add(real)
            return path
        plan.missing.append("/".join(parts))
        return None

    for file in manifest.files:
        copies = [
            _Copy(
                path,
                version.comment,
                version.sent_as,
                version.number,
                version.created_at,
                version.sha256,
            )
            for version in sorted(file.versions, key=lambda one: one.number)
            if (path := inside(file.name, version.file))
        ]
        if copies:
            plan.files[names.clean(file.name, "file")] = copies
    for note in manifest.notes:
        if path := inside(library.NOTES, note.file):
            plan.notes.append((note.title or path.stem, path))
    for photo in manifest.photos:
        if path := inside(library.PHOTOS, photo.file):
            plan.photos.append((photo.caption, path, photo.framing))
    return plan


def _walk(folder: Path) -> Iterator[Path]:
    """Every file, whatever the depth, without following links that lead elsewhere."""
    for root, folders, found in os.walk(folder, followlinks=False):
        folders[:] = sorted(name for name in folders if not name.startswith((".", "__MACOSX")))
        for name in sorted(found):
            path = Path(root, name)
            if name.startswith(".") or name.lower() in _IGNORED or path.is_symlink():
                continue
            yield path


def _guessed(folder: Path) -> _Plan:
    plan = _Plan()
    grouped: defaultdict[tuple[str, str], list[tuple[int, Path]]] = defaultdict(list)
    for count, path in enumerate(_walk(folder), 1):
        if count > _MOST:
            plan.beyond += 1
            continue
        stem, extension = names.split(path.name)
        kind = extension.lower()
        if kind in _NOTES and path.stat().st_size <= _LONGEST_NOTE:
            plan.notes.append((stem[:120], path))
        elif kind in _PHOTOS:
            plan.photos.append(("", path, CENTRED))
        else:
            number, base = 0, stem
            if ours := _OURS.match(path.name):
                number, base = int(ours["number"]), stem[ours.end() :]
            elif numbered := _NUMBERED.match(stem):
                number, base = int(numbered["number"]), numbered["base"]
            grouped[names.key(base), kind].append((number, path))
    for copies in grouped.values():
        copies.sort(key=lambda one: (one[0], one[1].stat().st_mtime))
        _group(folder, plan, copies)
    return plan


def _group(folder: Path, plan: _Plan, copies: list[tuple[int, Path]]) -> None:
    """Files that only differ by a number are the versions of one. Otherwise each is a file."""
    numbers = [number for number, _path in copies]
    versions = len(copies) > 1 and len(set(numbers)) == len(numbers)
    groups = [copies] if versions else [[copy] for copy in copies]
    for group in groups:
        first = group[0][1]
        name = first.name
        if versions:
            stem, extension = names.split(name)
            numbered = _NUMBERED.match(stem)
            ours = _OURS.match(name)
            stem = stem[ours.end() :] if ours else numbered["base"] if numbered else stem
            name = stem + extension
        # Two folders may hold the same name: the folder tells them apart.
        parents = first.relative_to(folder).parts[:-1]
        name = names.clean(name, "file")
        if plan.given.has(name) and parents:
            name = names.clean("-".join((*parents, name)), "file")
        plan.files[plan.given.give(name)] = [
            _Copy(path, sent_as=_readable(path.name), created_at=_dated(path))
            for _number, path in group
        ]


def _dated(path: Path) -> datetime | None:
    """When a file was changed, unless its archive said something that is not a date."""
    with suppress(ValueError, OverflowError, OSError):
        return _plausible(datetime.fromtimestamp(path.stat().st_mtime, UTC))
    return None


# Doing it


def start(user: User, name: str, title: str, *, remove: bool) -> Job:
    """Begin to turn a folder into a project. It goes on without the browser."""
    root = library.locate(FOLDER)
    folder = root / name
    if name != Path(name).name or folder.parent != root or not _plain_folder(folder):
        raise AppError(ErrorCode.NOT_FOUND, "Unknown folder", 404)
    current = _jobs.get(name)
    if current and current.state in _UNDER_WAY:
        return current
    job = _jobs[name] = Job()
    arguments = (job, user.id, folder, title, remove)
    Thread(target=_run, args=arguments, name="import", daemon=True).start()
    return job


def _run(job: Job, user_id: uuid.UUID, folder: Path, title: str, remove: bool) -> None:
    with _one_by_one, open_database() as db:
        job.state = State.RUNNING
        try:
            _import(db, job, db.get_one(User, user_id), folder, title, remove=remove)
            job.state = State.DONE
            logger.info(
                "import done",
                files=job.total,
                left=len(job.left),
                changed=len(job.changed),
                beyond=job.beyond,
            )
        except AppError as exc:
            logger.warning("import failed", code=exc.code.value)
            # The state comes last: someone may be reading them.
            job.error, job.state = exc.code, State.FAILED
        except Exception as exc:
            logger.error("import failed", error=type(exc).__name__, exc_info=exc)
            job.error, job.state = ErrorCode.INTERNAL, State.FAILED


def _import(  # noqa: PLR0913 - what was asked
    db: Session, job: Job, user: User, folder: Path, title: str, *, remove: bool
) -> None:
    plan = _plan(folder)
    if plan.newer:
        raise AppError(ErrorCode.EXPORT_TOO_NEW, "Exported by a newer Slicebook", 409)
    job.total = sum(1 for _path in plan.paths)
    job.beyond = plan.beyond
    about = plan.manifest
    project = projects.create(
        db,
        user,
        title,
        about.description if about else "",
        about.status if about else ProjectStatus.ACTIVE,
    )
    job.project_id = project.id
    taken: list[Path] = []
    # What is not as it was exported may be all that is left of it.
    doubtful: set[Path] = set()

    def attempt(path: Path, work: Callable[[], object]) -> None:
        """Leave aside what cannot be taken, and go on."""
        try:
            work()
            taken.append(path)
        except AppError as exc:
            if exc.code in {ErrorCode.DISK_FULL, ErrorCode.LIBRARY_UNAVAILABLE}:
                raise
            job.left.append(_readable(path.relative_to(folder).as_posix()))
        job.done += 1

    def bring(copy: _Copy, label: files.Label) -> None:
        version = files.adopt(db, project.id, user, copy.path, label).versions[-1]
        if copy.sha256 and copy.sha256 != version.sha256:
            job.changed.append(_readable(copy.path.relative_to(folder).as_posix()))
            doubtful.add(copy.path)

    for name, copies in plan.files.items():
        for copy in copies:
            label = files.Label(
                name, copy.comment, None, copy.number, copy.created_at, copy.sent_as
            )
            attempt(copy.path, lambda c=copy, k=label: bring(c, k))
    for note_title, path in plan.notes:

        def write(at: Path = path, words: str = note_title) -> None:
            notes.add(db, project.id, user, words.strip() or "Note", _note(at))

        attempt(path, write)
    kept: dict[str, uuid.UUID] = {}
    for caption, path, framing in plan.photos:

        def keep(at: Path = path, words: str = caption, part: int = framing) -> None:
            kept[at.name] = photos.adopt(db, project.id, user, at, words, framing=part).id

        attempt(path, keep)
    if about:
        _bring_history(db, project.id, user, about, kept)
        # A price that nobody had given may be the one of other projects.
        changes.catch_up(db)
    if remove:
        done = [path for path in taken if path not in doubtful]
        # The files that stay need their history.
        _remove(folder, done if plan.beyond else [*done, folder / library.MANIFEST])


def _note(path: Path) -> str:
    """The text of a note, of a size that can be written here."""
    # In UTF-8, a character takes four bytes at most.
    if path.stat().st_size <= 4 * _LONGEST_NOTE:
        text = path.read_bytes().decode(errors="replace")
        if len(text) <= _LONGEST_NOTE:
            return text
    raise AppError(ErrorCode.TOO_LARGE, "Longer than a note can be", 413)


def _bring_history(
    db: Session, project_id: uuid.UUID, user: User, about: _Manifest, kept: dict[str, uuid.UUID]
) -> None:
    """What an export knows beyond its files: roles, colours, origins, links, tags, prints..."""
    with changes.to(db, project_id) as project:
        # First: nothing may be waiting to be saved.
        _bring_hardware(db, project, user, about.hardware)
        project.links += [
            ProjectLink(title=link.title, url=link.url, created_by=user.id) for link in about.links
        ]
        project.tags = projects.clean_tags(about.tags)
        projects.name(project, projects.Credit(about.designer, about.license, about.origin))
        found = {names.key(file.name): file for file in project.files}
        versions = {
            (known, version.number): version
            for known, file in found.items()
            for version in file.versions
        }
        photos_by_id = {photo.id: photo for photo in project.photos}

        def version_of(name: str | None, number: int | None) -> FileVersion | None:
            return versions.get((names.key(name), number)) if name and number else None

        for described in about.files:
            file = found.get(names.key(names.clean(described.name, "file")))
            if file is None:
                continue
            file.role = described.role or file.role
            if described.color and re.fullmatch("#[0-9a-f]{6}", described.color):
                file.color = described.color
            good = version_of(file.name, described.good)
            file.good = good.number if good else None
            file.quantity = described.quantity
            file.yields = described.yields if described.quantity == 1 else 1
            for one in described.versions:
                if version := version_of(file.name, one.number):
                    origins = (version_of(source.name, source.number) for source in one.sources)
                    version.sources = [str(origin.id) for origin in origins if origin]
                    version.side = one.side
            if about.cover and about.cover.file == described.name:
                project.cover = file.id
        if about.cover and about.cover.photo:
            project.cover = kept.get(about.cover.photo)
        for one in about.prints:
            printed = version_of(one.file, one.number)
            entry = prints.restore(
                project, user, one.model_dump(exclude={"file", "photos", "spools"})
            )
            entry.spools = [spools.imported(used.model_dump()) for used in one.spools]
            entry.file_name = one.file[:120] if one.file else None
            entry.version_id = printed.id if printed else None
            for name in one.photos:
                if photo := photos_by_id.get(kept.get(name, uuid.UUID(int=0))):
                    photo.print_id = entry.id


def _bring_hardware(
    db: Session, project: Project, user: User, hardware: Sequence[_Hardware]
) -> None:
    """Its articles are the ones that have the same names here."""
    described = [articles.Described(**one.model_dump(exclude={"quantity"})) for one in hardware]
    with articles.alone():
        found = articles.pick_all(db, user.id, described)
        for one, article in zip(hardware, found, strict=True):
            articles.need(project, article, one.quantity, user.id)
        db.commit()


def _remove(folder: Path, taken: list[Path]) -> None:
    """Delete the originals that were copied, and the folders they leave empty."""
    with disk.reported():
        for path in taken:
            path.unlink(missing_ok=True)
        for root, _folders, _files in os.walk(folder, topdown=False):
            if not any(Path(root).iterdir()):
                Path(root).rmdir()
