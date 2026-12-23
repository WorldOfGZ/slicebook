"""Photos of a project."""

import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Header, Response, status
from fastapi.responses import FileResponse

from slicebook.api.access import Db, EditorDep, ViewerDep
from slicebook.schemas.projects import NewPhoto, Photo, PhotoUpdate
from slicebook.services import photos

router = APIRouter(prefix="/projects/{project_id}/photos", tags=["photos"])

IfNoneMatch = Annotated[str | None, Header(include_in_schema=False)]


@router.post("", operation_id="addPhoto", status_code=status.HTTP_201_CREATED)
def add_photo(db: Db, access: EditorDep, body: NewPhoto) -> Photo:
    """Turn a complete upload into a photo.

    Its position, its dates and everything else the camera wrote are removed first. The original
    is not kept.
    """
    photo = photos.add(
        db,
        access.project.id,
        access.user,
        body.upload_id,
        caption=body.caption,
        print_id=body.print_id,
    )
    return Photo.model_validate(photo)


@router.get("/{photo_id}/content", operation_id="getPhoto", response_class=FileResponse)
def get_photo(
    access: ViewerDep, photo_id: uuid.UUID, if_none_match: IfNoneMatch = None
) -> Response:
    """The photo."""
    return _picture(photos.content(access.project, photo_id), photo_id, if_none_match)


@router.get("/{photo_id}/preview", operation_id="previewPhoto", response_class=FileResponse)
def preview_photo(
    access: ViewerDep, photo_id: uuid.UUID, if_none_match: IfNoneMatch = None
) -> Response:
    """A small copy of the photo."""
    return _picture(photos.preview(access.project, photo_id), photo_id, if_none_match)


def _picture(path: Path, photo_id: uuid.UUID, known: str | None) -> Response:
    """A picture the browser may keep, but only shows after asking again: people sign out."""
    tag = f'"{photo_id.hex}"'
    headers = {"ETag": tag, "Cache-Control": "private, no-cache"}
    if known and tag in known:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return FileResponse(path, media_type="image/jpeg", headers=headers)


@router.patch("/{photo_id}", operation_id="updatePhoto")
def update_photo(db: Db, access: EditorDep, photo_id: uuid.UUID, body: PhotoUpdate) -> Photo:
    """Change the caption of a photo, or what small pictures show of it."""
    changed = photos.change(
        db, access.project.id, photo_id, caption=body.caption, framing=body.framing
    )
    return Photo.model_validate(changed)


@router.delete("/{photo_id}", operation_id="deletePhoto", status_code=status.HTTP_204_NO_CONTENT)
def delete_photo(db: Db, access: EditorDep, photo_id: uuid.UUID) -> None:
    """Move a photo to the trash."""
    photos.delete(db, access.project.id, access.user, photo_id)
