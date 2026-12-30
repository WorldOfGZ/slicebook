"""Finding which file of a project a printer works on (docs/adr/0021).

The same content leaves no doubt, but few people keep the G-code: they slice, and send it straight
to the printer. Some slicers send the pictures of the plate with it, which the project has too
(docs/adr/0042). They name the rest after the project, or after the first object of the plate. When
this fits a single project, it is probably that one. When two projects have it, nothing is said:
people choose (docs/adr/0029).
"""

import re
import unicodedata
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from slicebook.integrations.contract import IntegrationError, Job, Traces
from slicebook.models import Clue, FileVersion, ProjectFile
from slicebook.storage import names

# What slicers add to a name: "_PLA_1h7m", "_0.4n_0.2mm_PETG_MK4S_2h3m", "_plate_2".
_MATERIAL = r"(?:PLA|PETG|PCTG|ABS|ASA|TPU|TPE|PC|PA|PVA|HIPS|PP|PET)(?:[-+ ][A-Z0-9]+)?"
_TIME = r"(?=\d)(?:\d+d)?(?:\d+h)?(?:\d+m)?(?:\d+s)?"
_ADDED = re.compile(
    rf"(?:_[\d.]+n_[\d.]+mm_{_MATERIAL}_[^_]+_{_TIME}"
    rf"|_{_MATERIAL}_{_TIME}|_{_MATERIAL}|_{_TIME}|[_ ]plate[_ ]?\d+)$",
    re.IGNORECASE,
)
# What people add: "arm_v2".
_VERSION = re.compile(r"(?<![ ._-])[ ._-]+v(?:ersion)?[ ._-]?\d{1,3}$", re.IGNORECASE)
_BETWEEN = re.compile(r"[\s._-]+")
# Names that programs give when nobody did. They fit everything.
_NOBODY = {
    "assembly",
    "body",
    "cube",
    "mesh",
    "model",
    "object",
    "part",
    "plate",
    "print",
    "test",
    "untitled",
    "\u7ec4\u5408\u4f53",
}
_SHORTEST = 3
# As a file system allows. What a printer or a slicer sends can be as long as it wants, and is read
# several times over.
_LONGEST = 255


@dataclass(frozen=True)
class Match:
    """A version that a job comes from."""

    project_id: uuid.UUID
    file_id: uuid.UUID
    version_id: uuid.UUID
    file_name: str
    number: int
    plate: int | None
    # None when it is certain: the same content, or someone said so.
    clue: Clue | None = None


type Row = tuple[ProjectFile, FileVersion]

_KNOWN = (
    select(ProjectFile, FileVersion)
    .join(FileVersion, FileVersion.file_id == ProjectFile.id)
    .order_by(FileVersion.id.desc())
)


def bare(name: str) -> str:
    """What is left of a name without what slicers and people add to it, as it is written."""
    name = unicodedata.normalize("NFC", name.rpartition("/")[2][:_LONGEST])
    stem, extension = names.split(name)
    # "arm.stl" inside of "arm.stl_plate_1.gcode" is a name too.
    while extension:
        stem = _VERSION.sub("", _ADDED.sub("", stem))
        shorter, extension = names.split(stem)
        if not extension or extension.lower() not in {".gcode", ".3mf", ".stl", ".step", ".stp"}:
            break
        stem = shorter
    return _BETWEEN.sub(" ", _VERSION.sub("", stem)).strip()


def core(name: str) -> str:
    """The same, to compare it with another."""
    return bare(name).casefold()


def tells(wanted: str) -> bool:
    """Whether what is left of a name says something of what the file is."""
    return len(wanted) >= _SHORTEST and wanted not in _NOBODY


def recognise(db: Session, job: Job, digest: Callable[[], str]) -> Match | None:
    """The version that a job comes from, if any. ``digest`` reads the file of the printer."""
    if job.traces:
        rows = _alike(db, job.traces)
        for file, version in rows:
            for drawn in _drawn(version):
                if job.traces.md5 and drawn["md5"] == job.traces.md5:
                    return described(file, version, drawn["plate"])
        if same := pictured(rows, job.traces):
            # The same cube in two projects: its name may still tell.
            named = {one.project_id for one in fitting(rows, job)} if len(same) > 1 else set()
            found = [one for one in same if one.project_id in named] or same
            return found[0] if len(found) == 1 else None
    same_size = db.execute(_KNOWN.where(FileVersion.size == job.size)).all() if job.size else []
    if same_size:
        try:
            found = digest()
        except IntegrationError:
            # The name may still tell.
            found = ""
        for file, version in same_size:
            if version.sha256 == found:
                return described(file, version, None)
    found = fitting(last_versions(db), job)
    return found[0] if len(found) == 1 else None


def last_versions(db: Session, project_id: uuid.UUID | None = None) -> list[Row]:
    """The last version of each file, which gives its name to what is printed."""
    last = select(func.max(FileVersion.id)).group_by(FileVersion.file_id)
    query = _KNOWN.where(FileVersion.id.in_(last))
    if project_id:
        query = query.where(ProjectFile.project_id == project_id)
    return [(file, version) for file, version in db.execute(query)]


def _alike(db: Session, traces: Traces) -> list[Row]:
    """The versions, old ones too, that hold a picture or a G-code of the plate."""
    details = cast(FileVersion.details, String)
    wanted = [*traces.drawings, *([traces.md5] if traces.md5 else [])]
    if not wanted:
        return []
    held = or_(*(func.instr(details, one) > 0 for one in wanted))
    return [(file, version) for file, version in db.execute(_KNOWN.where(held))]


def closest(rows: Sequence[Row], job: Job) -> list[Match]:
    """What a job may come from, the most likely version of each project: its picture first."""
    found = pictured(rows, job.traces) if job.traces else []
    known = {one.project_id for one in found}
    return found + [one for one in fitting(rows, job) if one.project_id not in known]


def pictured(rows: Iterable[Row], traces: Traces) -> list[Match]:
    """The projects whose pictures are the most alike: the newest version of each one.

    A picture from above only shows where the objects are. With the other one, which shows them as
    they are, there are two in common.
    """
    best: dict[uuid.UUID, tuple[tuple[int, uuid.UUID], Match]] = {}
    for file, version in rows:
        for drawn in _drawn(version):
            common = len(set(traces.drawings) & set(drawn["drawings"]))
            rank = (common, version.id)
            if common and (file.project_id not in best or rank > best[file.project_id][0]):
                match = described(file, version, drawn["plate"], Clue.PICTURE)
                best[file.project_id] = rank, match
    most = max((common for (common, _version), _match in best.values()), default=0)
    return [match for (common, _version), match in best.values() if common == most]


def _plates(version: FileVersion) -> list[dict[str, Any]]:
    return (version.details or {}).get("plates", [])


def _drawn(version: FileVersion) -> list[dict[str, Any]]:
    return (version.details or {}).get("drawn", [])


def fitting(rows: Iterable[Row], job: Job) -> list[Match]:
    """What the name of a job fits: the most likely version of each project."""
    wanted = core(job.file)
    if not tells(wanted):
        return []
    found: defaultdict[uuid.UUID, list[tuple[ProjectFile, FileVersion, int | None]]]
    found = defaultdict(list)
    for file, version in rows:
        for name, plate in _names(file, version):
            if core(f"{name}.x") == wanted:
                found[file.project_id].append((file, version, plate))
    slicer = _letters(job.slicer)

    def likely(
        one: tuple[ProjectFile, FileVersion, int | None],
    ) -> tuple[bool, bool, bool, uuid.UUID]:
        _file, version, plate = one
        said = _letters((version.details or {}).get("slicer"))
        return (
            version.size == job.size,
            bool(slicer) and said.startswith(slicer),
            plate is not None,
            version.id,
        )

    best = (max(ones, key=likely) for ones in found.values())
    return [described(file, version, plate, Clue.NAME) for file, version, plate in best]


def _names(file: ProjectFile, version: FileVersion) -> Iterator[tuple[str, int | None]]:
    """The names that a slicer may give to what it makes of a version, and for which plate."""
    yield names.split(file.name)[0], None
    if version.sent_as:
        yield names.split(version.sent_as)[0], None
    for plate in _plates(version):
        yield from ((name, plate["number"]) for name in [plate["name"], *plate["objects"]] if name)


def _letters(text: str | None) -> str:
    return "".join(character for character in (text or "").lower() if character.isalpha())


def described(
    file: ProjectFile, version: FileVersion, plate: int | None, clue: Clue | None = None
) -> Match:
    """A version, as what a job comes from."""
    return Match(
        project_id=file.project_id,
        file_id=file.id,
        version_id=version.id,
        file_name=file.name,
        number=version.number,
        plate=plate,
        clue=clue,
    )
