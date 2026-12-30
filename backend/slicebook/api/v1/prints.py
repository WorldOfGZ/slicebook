"""The print journal, and what the home page shows."""

import uuid
from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, status
from pydantic import AwareDatetime

from slicebook.api.access import CallerDep, Db, EditorDep
from slicebook.api.v1.files import picture_of, picture_of_plate
from slicebook.models import FileRole, Result, User
from slicebook.models import Print as Entry
from slicebook.models.base import utc_now
from slicebook.schemas.projects import (
    Cost,
    FailedPiece,
    FilamentUse,
    NewPrint,
    Print,
    PrintInProject,
    RecentFile,
    Source,
    UsedSpool,
    WorkedSettings,
)
from slicebook.services import accounts, consumption, costs, made, prints, rights, spools, worked

in_project = APIRouter(prefix="/projects/{project_id}/prints", tags=["prints"])
router = APIRouter(tags=["prints"])


def describe_prints(db: Db, entries: Sequence[Entry]) -> list[Print]:
    """Prints with what is left of the versions they come from, whatever their projects."""
    authors = accounts.names(db, {entry.created_by for entry in entries})
    priced = costs.shown(db)
    source = spools.source(db)
    versions = prints.versions_of(db, entries)
    photos = prints.photos_of(db, entries)
    return [
        Print(
            id=entry.id,
            printed_at=entry.printed_at,
            result=entry.result,
            cause=entry.cause,
            version=Source(file_id=known[0], number=known[1])
            if (known := versions.get(entry.version_id))
            else None,
            file_name=entry.file_name,
            number=entry.number,
            plate=entry.plate,
            printer=entry.printer,
            seconds=entry.seconds,
            grams=entry.grams,
            spools=[_used(spool, source) for spool in entry.spools],
            failed_pieces=[FailedPiece.model_validate(one) for one in entry.failed_pieces],
            lost=entry.lost,
            cost=Cost.model_validate(entry.cost) if priced and entry.cost else None,
            lost_cost=made.lost(entry) if priced else None,
            notes=entry.notes,
            author=authors.get(entry.created_by),
            photos=photos[entry.id],
        )
        for entry in entries
    ]


def describe_recent(
    db: Db, user: User, estimate: costs.Estimate, limit: int, role: FileRole | None
) -> Iterator[RecentFile]:
    """The files that changed last, one after the other: some callers stop early."""
    for version, file, project in prints.recent_versions(db, user, limit, role):
        cost = estimate(version)
        yield RecentFile(
            project_id=project.id,
            project=project.title,
            file_id=file.id,
            name=file.name,
            role=file.role,
            number=version.number,
            comment=version.comment,
            created_at=version.created_at,
            object=picture_of(version),
            cost=Cost.model_validate(cost) if cost else None,
        )


def _used(spool: spools.Used, source: str | None) -> UsedSpool:
    # The one that is switched on would take this number for one of its own spools.
    other = source is not None and spool["source"] != source
    return UsedSpool.model_validate(
        {
            # Those of an import, or of a spool that is gone since, never had one.
            "look": None,
            **spool,
            "id": "" if other else spool["id"],
            "source": spools.source_name(spool["source"]),
        }
    )


def _written(body: NewPrint, now: datetime) -> prints.Written:
    partial = body.result == Result.PARTIAL
    return prints.Written(
        printed_at=body.printed_at or now,
        result=body.result,
        # A print that went well has nothing to explain.
        cause=None if body.result == Result.SUCCESS else body.cause,
        plate=body.plate,
        printer=body.printer,
        seconds=body.seconds,
        # People may only weigh each spool.
        grams=body.grams or round(sum(one.grams for one in body.spools or ()), 2) or None,
        spools=None
        if body.spools is None
        else [spools.Chosen(one.id, one.grams) for one in body.spools],
        failed_pieces=body.failed_pieces if partial else [],
        lost=body.lost if partial else None,
        notes=body.notes,
    )


def _printed(body: NewPrint) -> prints.Printed:
    return (body.version.file_id, body.version.number) if body.version else None


@in_project.post("", operation_id="addPrint", status_code=status.HTTP_201_CREATED)
def add_print(db: Db, access: EditorDep, body: NewPrint) -> Print:
    """Write a print down. Its photos follow, with its identifier."""
    entry = prints.add(
        db,
        access.project.id,
        access.user,
        _printed(body),
        _written(body, utc_now()),
        body.offer,
        alone=access.alone,
    )
    return describe_prints(db, [entry])[0]


@in_project.post("/costs", operation_id="pricePrints", status_code=status.HTTP_204_NO_CONTENT)
def price_prints(db: Db, access: EditorDep) -> None:
    """Work out what the prints without a cost came to, with the prices of today."""
    prints.price(db, access.project.id)


@in_project.put("/{print_id}", operation_id="updatePrint")
def update_print(db: Db, access: EditorDep, print_id: uuid.UUID, body: NewPrint) -> Print:
    """Correct a print."""
    entry = prints.change(
        db, access.project.id, print_id, _printed(body), _written(body, utc_now())
    )
    return describe_prints(db, [entry])[0]


@in_project.delete(
    "/{print_id}", operation_id="deletePrint", status_code=status.HTTP_204_NO_CONTENT
)
def delete_print(db: Db, access: EditorDep, print_id: uuid.UUID) -> None:
    """Move a print to the trash, with its photos."""
    prints.delete(db, access.project.id, access.user, print_id)


@router.get("/prints", operation_id="listPrints")
def list_prints(  # noqa: PLR0913, PLR0917 - the filters of a list
    db: Db,
    caller: CallerDep,
    before: Annotated[AwareDatetime | None, Query(description="Date of the last one read")] = None,
    result: Annotated[Result | None, Query(description="Only this result")] = None,
    spool: Annotated[str | None, Query(max_length=40, description="Only with this spool")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[PrintInProject]:
    """The prints of every project the caller can see, the last ones first."""
    found = prints.recent(db, caller.user, before=before, result=result, spool=spool, limit=limit)
    entries = [entry for entry, _project in found]
    described, printed = describe_prints(db, entries), prints.printed(db, entries)
    return [
        PrintInProject(
            project_id=project.id,
            project=project.title,
            editable=rights.can_edit(project, caller.user),
            object=picture_of_plate(version, entry.plate)
            if (version := printed.get(entry.version_id))
            else None,
            print=one,
        )
        for one, (entry, project) in zip(described, found, strict=True)
    ]


@router.get("/prints/filament", operation_id="addUpFilament")
def add_up_filament(
    db: Db,
    caller: CallerDep,
    between: Annotated[
        list[AwareDatetime],
        Query(
            min_length=2,
            max_length=121,
            description="Moments, such as the first of each month where the reader lives. What was "
            "used is added up from each one to the next",
        ),
    ],
    spool: Annotated[str | None, Query(max_length=40, description="Only from this spool")] = None,
) -> FilamentUse:
    """The filament that the prints the caller can see used, and what of it gave nothing."""
    found = consumption.add_up(db, caller.user, between, spool)
    return FilamentUse.model_validate(found, from_attributes=True)


@router.get("/prints/settings", operation_id="listWorkedSettings")
def list_worked_settings(
    db: Db,
    caller: CallerDep,
    name: Annotated[str, Query(max_length=200, description="Of the filament, as its spools say")],
    material: Annotated[str | None, Query(max_length=100)] = None,
) -> list[WorkedSettings]:
    """The settings that a filament printed well with, those that were used most first.

    They come from the files of the good prints that the caller can see.
    """
    found = worked.with_filament(db, caller.user, name, material)
    return [WorkedSettings.model_validate(one) for one in found]


@router.get("/recent-files", operation_id="listRecentFiles")
def list_recent_files(
    db: Db,
    caller: CallerDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 8,
    role: FileRole | None = None,
) -> list[RecentFile]:
    """The files that changed last, in every project the caller can see."""
    return list(describe_recent(db, caller.user, costs.estimator(db), limit, role))
