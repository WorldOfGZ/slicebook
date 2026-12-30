"""Files that wait for a project. Each person only reaches their own (docs/adr/0034)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Query, status
from fastapi.responses import FileResponse

from slicebook.api.access import CallerDep, Db
from slicebook.api.v1.files import PICTURE_HEADERS, PIECES, describe_place, upload_state
from slicebook.core.http import MAX_PIECE
from slicebook.models import User
from slicebook.schemas.projects import (
    NewUpload,
    NewWaitingFile,
    Place,
    Sorting,
    UploadState,
    WaitingFileView,
)
from slicebook.schemas.shapes import Drawing, Picture
from slicebook.services import uploads, waiting

router = APIRouter(prefix="/waiting", tags=["waiting"])
_CREATED = status.HTTP_201_CREATED
_DONE = status.HTTP_204_NO_CONTENT
_BYTES = "application/octet-stream"


def _describe(found: waiting.Waiting, user: User) -> WaitingFileView:
    file = found.file
    plates = (file.details or {}).get("plates", [])
    return WaitingFileView(
        id=file.id,
        name=file.name,
        size=file.size,
        created_at=file.created_at,
        analysis=file.analysis,
        picture=Picture.model_validate(file.picture) if file.picture else None,
        plate=next((plate["number"] for plate in plates if plate["picture"]), None),
        known=describe_place(found.known, user) if found.known else None,
        places=[describe_place(one, user) for one in found.places],
        title=found.title,
    )


@router.get("", operation_id="listWaitingFiles")
def list_waiting_files(db: Db, caller: CallerDep) -> list[WaitingFileView]:
    """The files that the caller sent without a project, the last one first."""
    return [_describe(one, caller.user) for one in waiting.list_own(db, caller.user)]


@router.post("/uploads", operation_id="startWaitingUpload", status_code=_CREATED)
def start_upload(db: Db, caller: CallerDep, body: NewUpload) -> UploadState:
    """Announce a file that has no project yet. It is then sent like any other."""
    return upload_state(waiting.start(db, caller.user, body.size))


@router.get("/uploads/{upload_id}", operation_id="getWaitingUpload")
def get_upload(db: Db, caller: CallerDep, upload_id: uuid.UUID) -> UploadState:
    """How far an upload is, to go on after a lost connection."""
    return upload_state(uploads.find(db, None, caller.user, upload_id))


@router.put(
    "/uploads/{upload_id}",
    operation_id="sendWaitingPiece",
    max_body_size=MAX_PIECE,
    description=PIECES,
)
def send_piece(
    db: Db,
    caller: CallerDep,
    upload_id: uuid.UUID,
    offset: Annotated[int, Query(ge=0, description="Where this piece starts in the file")],
    body: Annotated[bytes, Body(media_type=_BYTES)],
) -> UploadState:
    """Send the next piece."""
    upload = uploads.find(db, None, caller.user, upload_id)
    uploads.append(upload, offset, body)
    return upload_state(upload)


@router.delete("/uploads/{upload_id}", operation_id="cancelWaitingUpload", status_code=_DONE)
def cancel_upload(db: Db, caller: CallerDep, upload_id: uuid.UUID) -> None:
    """Give up on an upload. Otherwise it is forgotten after a day."""
    uploads.cancel(db, uploads.find(db, None, caller.user, upload_id))


@router.post("", operation_id="addWaitingFile", status_code=_CREATED)
def add_waiting_file(db: Db, caller: CallerDep, body: NewWaitingFile) -> WaitingFileView:
    """Keep a complete upload until it gets a project. Asking twice adds it once.

    The same file sent again takes the place of the one that waits.
    """
    file = waiting.add(db, caller.user, body.upload_id, body.name)
    return _describe(waiting.describe(db, caller.user, file), caller.user)


@router.post("/{waiting_id}/sort", operation_id="sortWaitingFile")
def sort_waiting_file(db: Db, caller: CallerDep, waiting_id: uuid.UUID, body: Sorting) -> Place:
    """Give a file its project, where it becomes a version. Returns where it went.

    Asking twice does it once.
    """
    return describe_place(
        waiting.sort(
            db,
            caller.user,
            waiting_id,
            project_id=body.project_id,
            file_id=body.file_id,
            title=body.title,
        ),
        caller.user,
    )


@router.delete("/{waiting_id}", operation_id="removeWaitingFile", status_code=_DONE)
def remove_waiting_file(db: Db, caller: CallerDep, waiting_id: uuid.UUID) -> None:
    """Delete a file for good. It was in no project, so the trash does not get it."""
    waiting.remove(db, caller.user, waiting_id)


@router.get(
    "/{waiting_id}/content", operation_id="downloadWaitingFile", response_class=FileResponse
)
def download_waiting_file(db: Db, caller: CallerDep, waiting_id: uuid.UUID) -> FileResponse:
    """The file itself, as it was sent."""
    file = waiting.find(db, caller.user, waiting_id)
    # Always a download: a file from someone else is never opened as a page of this site.
    return FileResponse(waiting.content(file), filename=file.name, media_type=_BYTES)


@router.put("/{waiting_id}/picture", operation_id="drawWaitingFile", max_body_size=MAX_PIECE)
def draw_waiting_file(
    db: Db,
    caller: CallerDep,
    waiting_id: uuid.UUID,
    drawing: Annotated[Drawing, Query()],
    body: Annotated[bytes, Body(media_type=_BYTES)],
) -> WaitingFileView:
    """Keep the picture of an object, as WebP or PNG, and its size. The version gets them later."""
    file = waiting.draw(db, waiting.find(db, caller.user, waiting_id), body, drawing)
    return _describe(waiting.describe(db, caller.user, file), caller.user)


@router.get("/{waiting_id}/picture", operation_id="getWaitingPicture", response_class=FileResponse)
def get_waiting_picture(
    db: Db,
    caller: CallerDep,
    waiting_id: uuid.UUID,
    plate: Annotated[int | None, Query(description="A plate of a sliced file")] = None,
) -> FileResponse:
    """The picture of an object or of a plate."""
    path = waiting.picture(waiting.find(db, caller.user, waiting_id), plate)
    return FileResponse(path, media_type="image/webp", headers=PICTURE_HEADERS)
