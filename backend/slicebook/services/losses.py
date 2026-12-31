"""The files that say less since they were read again, for administrators (docs/adr/0055)."""

import uuid
from dataclasses import dataclass

from sqlalchemy import ColumnElement, func, null, select, update
from sqlalchemy.orm import Session

from slicebook.metadata import said
from slicebook.metadata.said import Lost
from slicebook.models import Analysis, FileVersion, Project, ProjectFile
from slicebook.services import analysis

# When every file lost its picture, a few of them say it as well as all.
_MOST = 100
_ORDER = {what: place for place, what in enumerate(Lost)}


@dataclass(frozen=True)
class Loss:
    """Something that a file does not say any more, on one plate or as a whole."""

    what: Lost
    plate: int | None


@dataclass(frozen=True)
class Less:
    """A version that says less than it did."""

    project_id: uuid.UUID
    project: str
    file_id: uuid.UUID
    file: str
    number: int
    lost: list[Loss]


@dataclass(frozen=True)
class Losses:
    """What is known once the files were read again."""

    # How many still have to be: what is lost is only known at the end.
    pending: int
    files: list[Less]
    more: int


def _less() -> ColumnElement[bool]:
    return FileVersion.lost.is_not(None)


def found(db: Session) -> Losses:
    """The files that say less, those of the same project together."""
    total = func.count(FileVersion.id)
    pending = db.scalar(select(total).where(FileVersion.analysis == Analysis.PENDING)) or 0
    count = db.scalar(select(total).where(_less())) or 0
    rows = db.execute(
        select(FileVersion, ProjectFile, Project)
        .join(ProjectFile, FileVersion.file_id == ProjectFile.id)
        .join(Project, ProjectFile.project_id == Project.id)
        .where(_less())
        .order_by(func.lower(Project.title), ProjectFile.name, FileVersion.number)
        .limit(_MOST)
    )
    files = [
        Less(project.id, project.title, file.id, file.name, version.number, _described(version))
        for version, file, project in rows
    ]
    return Losses(pending, files, count - len(files))


def _described(version: FileVersion) -> list[Loss]:
    """In the words of the interface: ten settings that are gone are said once."""
    lost = {Loss(said.about((name, plate)), plate) for name, plate in version.lost or []}
    return sorted(lost, key=lambda one: (one.plate or 0, _ORDER[one.what]))


def read_again(db: Session) -> None:
    """Read these files once more: a disk that was slow, or a file that was put back."""
    settled = FileVersion.analysis.in_((Analysis.DONE, Analysis.FAILED))
    db.execute(update(FileVersion).where(_less(), settled).values(analysis=Analysis.PENDING))
    db.commit()
    analysis.wake()


def forget(db: Session) -> None:
    """Leave it at that: what the files say now is what the next reading is compared with."""
    db.execute(update(FileVersion).where(_less()).values(lost=null()))
    db.commit()
