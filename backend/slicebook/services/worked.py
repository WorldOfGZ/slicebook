"""The settings that a filament printed well with, from the prints that people wrote down.

Nothing more is asked: the file of a print says how it was sliced, and the print says that it was
good. A version that is gone says nothing any more.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.integrations.contract import material_name
from slicebook.models import FileVersion, Print, Project, Result, User
from slicebook.services import instance, rights


@dataclass
class Worked:
    """What the good prints of a filament have in common, and the last one of them."""

    # As the file names it: the same temperature is not as hot on another one.
    printer: str | None
    nozzle: int
    bed: int | None
    surface: str | None
    # Of the last one, like all that follows.
    profile: str | None
    printed_at: datetime
    project_id: uuid.UUID
    project: str
    prints: int = 1


def with_filament(db: Session, user: User, name: str, material: str | None) -> list[Worked]:
    """The settings that went well with a filament, those that were used most first.

    A filament is a name and a material: the next spool of the same one prints like this one.
    """
    if not instance.read(db).print_journal:
        return []
    query = (
        select(Print, Project)
        .join(Project)
        .where(Print.result == Result.SUCCESS, Print.version_id.is_not(None))
        .order_by(Print.printed_at.desc(), Print.id.desc())
    )
    of = (name, material_name(material or ""))
    good = [
        (entry, project)
        for entry, project in db.execute(rights.visible(query, user))
        if any((one["name"], material_name(one["material"] or "")) == of for one in entry.spools)
    ]
    files = _details(db, [entry for entry, _project in good])
    found: dict[tuple[Any, ...], Worked] = {}
    for entry, project in good:
        details = files.get(entry.version_id) or {}
        slicing = details.get("slicing") or {}
        one = _loaded(slicing, of[1])
        if one is None:
            continue
        key = (details.get("printer"), one["nozzle"], one["bed"], slicing.get("bed"))
        if known := found.get(key):
            known.prints += 1
            continue
        found[key] = Worked(
            *key,
            profile=one["profile"],
            printed_at=entry.printed_at,
            project_id=project.id,
            project=project.title,
        )
    return sorted(found.values(), key=lambda one: -one.prints)


def _details(
    db: Session, entries: Sequence[Print]
) -> dict[uuid.UUID | None, dict[str, Any] | None]:
    wanted = {entry.version_id for entry in entries}
    query = select(FileVersion.id, FileVersion.details).where(FileVersion.id.in_(wanted))
    return {version_id: details for version_id, details in db.execute(query)}


def _loaded(slicing: dict[str, Any], material: str) -> dict[str, Any] | None:
    """The profile that a file prints this filament with, when there is no doubt."""
    known = slicing.get("filaments", [])
    if len(known) > 1:
        known = [one for one in known if material_name(one["type"] or "") == material]
    return known[0] if len(known) == 1 and known[0]["nozzle"] else None
