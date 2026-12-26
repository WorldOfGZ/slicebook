"""Search, and import of folders."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field, StringConstraints

from slicebook.api.access import AdminDep, CallerDep, Db
from slicebook.api.v1.files import describe_picture
from slicebook.core.errors import ErrorCode
from slicebook.models import CENTRED
from slicebook.schemas.projects import Framing, ObjectPicture, Title
from slicebook.services import imports, search
from slicebook.services.imports import State
from slicebook.services.search import HitKind

router = APIRouter()


class Hit(BaseModel):
    """Something that was found."""

    kind: HitKind
    project_id: uuid.UUID
    project: str
    title: str
    excerpt: str
    file_id: uuid.UUID | None
    object: ObjectPicture | None = Field(description="Of the file, or else of the project")
    cover: uuid.UUID | None = Field(description="First photo of the project")
    cover_framing: Framing = Field(description="The framing of that photo")


@router.get("/search", operation_id="search", tags=["search"])
def find(
    db: Db,
    caller: CallerDep,
    q: Annotated[str, Query(min_length=1, max_length=200, description="Every word must match")],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[Hit]:
    """Projects, files, notes and links that hold every word, whatever the case and accents."""
    return [
        Hit(
            kind=hit.kind,
            project_id=hit.project.id,
            project=hit.project.title,
            title=hit.title,
            excerpt=hit.excerpt,
            file_id=hit.file_id,
            object=describe_picture(*hit.object) if hit.object else None,
            cover=hit.cover.id if hit.cover else None,
            cover_framing=hit.cover.framing if hit.cover else CENTRED,
        )
        for hit in search.find(db, caller.user, q, limit)
    ]


class ImportJob(BaseModel):
    """How far an import is."""

    state: State
    done: int
    total: int
    project_id: uuid.UUID | None
    left: list[str] = Field(description="Files that could not be taken, and stay where they are")
    changed: list[str] = Field(
        description="Versions that came, but whose content is not what the export says"
    )
    beyond: int = Field(
        description="How many files stay where they are: there were too many for one project"
    )
    error: ErrorCode | None


class ImportFile(BaseModel):
    """A file that a folder would give."""

    name: str
    versions: int


class ImportFolder(BaseModel):
    """A folder that can become a project."""

    name: str
    title: str
    files: list[ImportFile]
    notes: int
    photos: int
    size: int
    exported: bool = Field(description="Exported by Slicebook: its history comes with it")
    missing: list[str] = Field(description="Files that the export names, and that are not there")
    job: ImportJob | None
    newer: bool = Field(description="Exported by a newer Slicebook: it cannot be imported here")
    beyond: int = Field(description="How many files would stay there: there are too many for one")


class NewImport(BaseModel):
    """Turn a folder into a project."""

    name: Annotated[str, StringConstraints(min_length=1, max_length=255)]
    title: Title
    remove: bool = Field(default=False, description="Delete the originals once they are copied")


def _job(job: imports.Job) -> ImportJob:
    return ImportJob(
        state=job.state,
        done=job.done,
        total=job.total,
        project_id=job.project_id,
        left=job.left[:100],
        changed=job.changed[:100],
        beyond=job.beyond,
        error=job.error,
    )


@router.get("/imports", operation_id="listImports", tags=["imports"])
def list_imports(_caller: AdminDep) -> list[ImportFolder]:
    """The folders that wait in the _import folder of the library, and what they would become."""
    return [
        ImportFolder(
            name=found.name,
            title=found.title,
            files=[ImportFile(name=name, versions=count) for name, count in found.files.items()],
            notes=found.notes,
            photos=found.photos,
            size=found.size,
            exported=found.exported,
            missing=found.missing[:100],
            job=_job(found.job) if found.job else None,
            newer=found.newer,
            beyond=found.beyond,
        )
        for found in imports.look()
    ]


@router.post(
    "/imports", operation_id="startImport", status_code=status.HTTP_202_ACCEPTED, tags=["imports"]
)
def start_import(caller: AdminDep, body: NewImport) -> ImportJob:
    """Turn a folder into a project. It goes on by itself: ask for the list to follow it."""
    return _job(imports.start(caller.user, body.name, body.title, remove=body.remove))
