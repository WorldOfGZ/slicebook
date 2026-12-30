"""What the files of a project say of who designed them, read when someone asks and never kept.

A name is about a person: it only enters the database when someone chooses to write it.
"""

from dataclasses import dataclass
from pathlib import Path
from threading import BoundedSemaphore

from pydantic import TypeAdapter

from slicebook.core.errors import AppError
from slicebook.metadata.credits import EXTENSIONS, Credit
from slicebook.models import Project
from slicebook.services import isolated
from slicebook.storage import library, names

_SECONDS = 20
# A project rarely comes from more designers, and each file may be on a slow disk.
_MOST_FILES = 12
# Each one is a process: a home server has other things to do.
_places = BoundedSemaphore(2)


@dataclass(frozen=True)
class Proposal:
    """What one file says."""

    file: str
    designer: str
    license: str


def proposed(project: Project) -> list[Proposal]:
    """What the 3MF files of a project say, each answer once."""
    asked: list[tuple[str, Path]] = []
    for file in project.files:
        if names.split(file.name)[1].lower() not in EXTENSIONS:
            continue
        try:
            path = library.existing(project.folder, file.name, file.shown.filename)
        except AppError:
            # The library is away, or this file is: it can still be typed.
            continue
        asked.append((file.name, path))
        if len(asked) == _MOST_FILES:
            break
    if not asked:
        return []
    with _places:
        try:
            printed = isolated.run(
                ".credits", *(str(path) for _name, path in asked), seconds=_SECONDS, kind=".3mf"
            )
            said = TypeAdapter(list[Credit]).validate_json(printed)
        except isolated.Failed, ValueError:
            return []
    found: dict[tuple[str, str], Proposal] = {}
    for (name, _path), credit in zip(asked, said, strict=True):
        if credit.designer or credit.license:
            key = (credit.designer, credit.license)
            found.setdefault(key, Proposal(name, credit.designer, credit.license))
    return list(found.values())
