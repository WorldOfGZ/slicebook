"""What is to be printed: one list for everyone, as far as each one sees the projects."""

import uuid

from fastapi import APIRouter, status

from slicebook.api.access import CallerDep, Db, EditorDep
from slicebook.api.v1.files import picture_of_plate
from slicebook.api.v1.prints import describe_prints
from slicebook.metadata.details import Plate
from slicebook.models import FileVersion, Project
from slicebook.models import Planned as Line
from slicebook.schemas.projects import (
    NewPlanned,
    Planned,
    PlannedInProject,
    PlannedUpdate,
    Source,
)
from slicebook.services import planned, rights

in_project = APIRouter(prefix="/projects/{project_id}/planned", tags=["prints"])
router = APIRouter(tags=["prints"])


def describe_planned(db: Db, project: Project) -> list[Planned]:
    """What is on the list for a project."""
    versions = {one.id: one for file in project.files for one in file.versions}
    return [_describe(line, versions[line.version_id]) for line in planned.of(db, project)]


def _describe(line: Line, version: FileVersion) -> Planned:
    return Planned(
        id=line.id,
        version=Source(file_id=version.file_id, number=version.number),
        plate=line.plate,
        copies=line.copies,
    )


def _takes(version: FileVersion, plate: int | None) -> Plate | None:
    plates = (version.details or {}).get("plates", [])
    found = next((one for one in plates if plate in {None, one["number"]}), None)
    return Plate.model_validate(found) if found else None


@router.get("/planned", operation_id="listPlanned")
def list_planned(db: Db, caller: CallerDep) -> list[PlannedInProject]:
    """What is to be printed in every project the caller can see, the first asked for first."""
    found = planned.visible(db, caller.user)
    told = planned.last_prints(db, found)
    prints = {one.id: one for one in describe_prints(db, list(told.values()))}
    return [
        PlannedInProject(
            **_describe(one.planned, one.version).model_dump(),
            project_id=one.project.id,
            project=one.project.title,
            editable=rights.can_edit(one.project, caller.user),
            file_name=one.file.name,
            good=good.number if (good := one.file.chosen) and good != one.version else None,
            object=picture_of_plate(one.version, one.planned.plate),
            takes=_takes(one.version, one.planned.plate),
            last=prints[told[one.planned.id].id] if one.planned.id in told else None,
        )
        for one in found
    ]


@in_project.post("", operation_id="addPlanned", status_code=status.HTTP_201_CREATED)
def add_planned(db: Db, access: EditorDep, body: NewPlanned) -> Planned:
    """Put a version on the list. One that is there already is wanted that many times more."""
    wanted = (body.version.file_id, body.version.number)
    line = planned.add(db, access.project.id, access.user, wanted, body.plate, body.copies)
    return Planned(id=line.id, version=body.version, plate=line.plate, copies=line.copies)


@in_project.put(
    "/{planned_id}", operation_id="updatePlanned", status_code=status.HTTP_204_NO_CONTENT
)
def update_planned(db: Db, access: EditorDep, planned_id: uuid.UUID, body: PlannedUpdate) -> None:
    """Say how many times it is still to be printed."""
    planned.change(db, access.project.id, planned_id, body.copies)


@in_project.delete(
    "/{planned_id}", operation_id="deletePlanned", status_code=status.HTTP_204_NO_CONTENT
)
def delete_planned(db: Db, access: EditorDep, planned_id: uuid.UUID) -> None:
    """Take it off the list. It does not go through the trash."""
    planned.remove(db, access.project.id, planned_id)
