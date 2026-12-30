"""Uploads, files and versions."""

import uuid
from collections.abc import Sequence
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Body, Query, status
from fastapi.responses import FileResponse

from slicebook.api.access import CallerDep, Db, EditorDep, ViewerDep
from slicebook.core.http import MAX_PIECE
from slicebook.metadata.details import Comparison, Details
from slicebook.models import FileVersion, ProjectFile, Upload, User
from slicebook.schemas.projects import (
    Cost,
    File,
    FileColor,
    FileUpdate,
    GoodVersion,
    Handover,
    NewUpload,
    NewVersion,
    ObjectPicture,
    Photo,
    Place,
    Source,
    Sources,
    UndrawnFile,
    UploadState,
    Version,
    VersionSide,
    VersionUpdate,
)
from slicebook.schemas.shapes import Drawing, Picture, Shape
from slicebook.services import (
    accounts,
    comparison,
    copies,
    costs,
    files,
    handovers,
    projects,
    shares,
    uploads,
)
from slicebook.storage import names, pictures

router = APIRouter(prefix="/projects/{project_id}", tags=["files"])
everywhere = APIRouter(tags=["files"])
_CREATED = status.HTTP_201_CREATED
_DONE = status.HTTP_204_NO_CONTENT
_BYTES = "application/octet-stream"
_VERSION = "/files/{file_id}/versions/{number}"
_PlateOr0 = Annotated[int, Query(ge=0, description="A plate, or 0 for the whole object")]
PIECES = (
    f"Send the next piece, up to {MAX_PIECE // 1024 // 1024} MiB. A piece that does not start "
    "where the last one ended is ignored: go on from `received`. If something in between answers "
    "413, send smaller pieces."
)
# Kept for a while: showing a library again must be immediate. Asked again after signing out.
PICTURE_HEADERS = {"Cache-Control": "private, max-age=3600"}


def disposition(name: str) -> str:
    """Tell a browser to save, under a name in any language (RFC 6266).

    Not all of them read it: the same name in plain letters comes first.
    """
    return f"attachment; filename=\"{names.ascii_only(name)}\"; filename*=utf-8''{quote(name)}"


def describe_files(
    db: Db, found: Sequence[ProjectFile], estimate: costs.Estimate | None = None
) -> list[File]:
    """Files with their versions and the names of who sent them."""
    senders = {version.created_by for file in found for version in file.versions}
    authors = accounts.names(db, senders)
    origins = files.locate(db, found)
    estimate = estimate or costs.estimator(db)
    return [
        File(
            id=file.id,
            name=file.name,
            role=file.role,
            color=file.color,
            cleaned=shares.cleaned(file.name),
            good=file.chosen.number if file.chosen else None,
            quantity=file.quantity,
            yields=file.yields,
            versions=[
                Version(
                    number=version.number,
                    size=version.size,
                    sha256=version.sha256,
                    comment=version.comment,
                    sent_as=version.sent_as,
                    created_at=version.created_at,
                    author=authors.get(version.created_by),
                    analysis=version.analysis,
                    details=Details.model_validate(version.details) if version.details else None,
                    shape=Shape.model_validate(version.shape) if version.shape else None,
                    picture=Picture.model_validate(version.picture) if version.picture else None,
                    side=version.side,
                    cost=Cost.model_validate(cost) if (cost := estimate(version)) else None,
                    light=pictures.lights(version.id),
                    sources=[
                        Source(file_id=origins[one][0], number=origins[one][1])
                        for one in version.sources
                        # One that was deleted may come back from the trash.
                        if one in origins
                    ],
                )
                for version in file.versions
            ],
        )
        for file in found
    ]


def describe_picture(version: FileVersion, plate: int | None) -> ObjectPicture:
    """Where the picture of a version is."""
    drawn = Picture.model_validate(version.picture) if version.picture and not plate else None
    return ObjectPicture(file_id=version.file_id, number=version.number, plate=plate, picture=drawn)


def picture_of(version: FileVersion) -> ObjectPicture | None:
    """The object of a version, or else its first plate that has a picture."""
    if version.picture:
        return describe_picture(version, None)
    for plate in (version.details or {}).get("plates", []):
        if plate["picture"]:
            return describe_picture(version, plate["number"])
    return None


def picture_of_plate(version: FileVersion, plate: int | None) -> ObjectPicture | None:
    """The picture of a plate, or else of the object."""
    for one in (version.details or {}).get("plates", []):
        if one["number"] == plate and one["picture"]:
            return describe_picture(version, plate)
    return picture_of(version)


def describe_place(found: copies.Place, user: User) -> Place:
    """Where a file is, or could go."""
    file = found.file
    return Place(
        project_id=found.project.id,
        project=found.project.title,
        file_id=file.id if file else None,
        file=file.name if file else None,
        number=found.number,
        mine=found.is_of(user),
    )


def upload_state(upload: Upload) -> UploadState:
    """How far an upload is."""
    return UploadState(id=upload.id, size=upload.size, received=uploads.received(upload))


@router.post("/uploads", operation_id="startUpload", status_code=_CREATED)
def start_upload(db: Db, access: EditorDep, body: NewUpload) -> UploadState:
    """Announce a file or a photo. It is refused now if it is too large or if the disk is full."""
    return upload_state(uploads.start(db, access.project.id, access.user, body.size))


@router.get("/uploads/{upload_id}", operation_id="getUpload")
def get_upload(db: Db, access: EditorDep, upload_id: uuid.UUID) -> UploadState:
    """How far an upload is, to go on after a lost connection."""
    return upload_state(uploads.find(db, access.project.id, access.user, upload_id))


@router.put(
    "/uploads/{upload_id}",
    operation_id="sendPiece",
    max_body_size=MAX_PIECE,
    description=PIECES,
)
def send_piece(
    db: Db,
    access: EditorDep,
    upload_id: uuid.UUID,
    offset: Annotated[int, Query(ge=0, description="Where this piece starts in the file")],
    body: Annotated[bytes, Body(media_type=_BYTES)],
) -> UploadState:
    """Send the next piece."""
    upload = uploads.find(db, access.project.id, access.user, upload_id)
    uploads.append(upload, offset, body)
    return upload_state(upload)


@router.get("/uploads/{upload_id}/copy", operation_id="findCopy")
def find_copy(db: Db, access: EditorDep, upload_id: uuid.UUID) -> Place | None:
    """Where the content of a complete upload is already, in a project that the caller can see.

    Null when it is new. This only informs: the upload can be added all the same.
    """
    found = copies.of_upload(db, access.project.id, access.user, upload_id, alone=access.alone)
    return describe_place(found, access.user) if found else None


@router.delete("/uploads/{upload_id}", operation_id="cancelUpload", status_code=_DONE)
def cancel_upload(db: Db, access: EditorDep, upload_id: uuid.UUID) -> None:
    """Give up on an upload. Otherwise it is forgotten after a day."""
    uploads.cancel(db, uploads.find(db, access.project.id, access.user, upload_id))


@router.post("/files", operation_id="addVersion", status_code=_CREATED)
def add_version(db: Db, access: EditorDep, body: NewVersion) -> File:
    """Turn a complete upload into a version. Asking twice adds it once."""
    label = files.Label(body.name, body.comment, file_id=body.file_id)
    file = files.add_version(db, access.project.id, access.user, body.upload_id, label)
    return describe_files(db, [file])[0]


@router.patch("/files/{file_id}", operation_id="updateFile")
def update_file(db: Db, access: EditorDep, file_id: uuid.UUID, body: FileUpdate) -> File:
    """Rename a file, correct its role, or say how many of it an object takes."""
    file = files.change(
        db,
        access.project.id,
        file_id,
        name=body.name,
        role=body.role,
        quantity=body.quantity,
        yields=body.yields,
    )
    return describe_files(db, [file])[0]


@router.delete("/files/{file_id}", operation_id="deleteFile", status_code=_DONE)
def delete_file(db: Db, access: EditorDep, file_id: uuid.UUID) -> None:
    """Move a file to the trash, with all its versions."""
    files.delete(db, access.project.id, access.user, file_id)


@router.get(f"{_VERSION}/content", operation_id="downloadVersion", response_class=FileResponse)
def download_version(access: ViewerDep, file_id: uuid.UUID, number: int) -> FileResponse:
    """The file itself, as it was sent."""
    path, name = files.content(access.project, file_id, number)
    # Always a download: a file from someone else is never opened as a page of this site.
    return FileResponse(path, filename=name, media_type=_BYTES)


@router.get(f"{_VERSION}/settings", operation_id="compareSettings")
def compare_settings(
    access: ViewerDep, file_id: uuid.UUID, number: int, since: Annotated[int, Query(ge=1)]
) -> Comparison:
    """What changes in all the settings of a sliced file, since another version of it."""
    return comparison.settings(access.project, file_id, number, since)


@router.post(f"{_VERSION}/handover", operation_id="handOver", status_code=_CREATED)
def hand_over(db: Db, access: ViewerDep, file_id: uuid.UUID, number: int) -> Handover:
    """An address where a slicer, which has no session, can fetch a version for a few minutes."""
    made = handovers.offer(db, access.user, access.project.id, file_id, number)
    return Handover(path=f"/s/open/{made.secret}/{made.name}", until=made.until)


@router.patch(_VERSION, operation_id="updateVersion")
def update_version(
    db: Db, access: EditorDep, file_id: uuid.UUID, number: int, body: VersionUpdate
) -> File:
    """Say what a version is about."""
    file = files.comment(db, access.project.id, file_id, number, body.comment)
    return describe_files(db, [file])[0]


@router.post(f"{_VERSION}/restore", operation_id="restoreVersion", status_code=_CREATED)
def restore_version(db: Db, access: EditorDep, file_id: uuid.UUID, number: int) -> File:
    """Make an old version the current one again. A new version gets its content."""
    file = files.restore(db, access.project.id, access.user, file_id, number)
    return describe_files(db, [file])[0]


@router.delete(_VERSION, operation_id="deleteVersion", status_code=_DONE)
def delete_version(db: Db, access: EditorDep, file_id: uuid.UUID, number: int) -> None:
    """Move one version to the trash. The file goes with its last one."""
    files.delete_version(db, access.project.id, access.user, file_id, number)


@router.put("/files/{file_id}/color", operation_id="paintFile")
def paint_file(db: Db, access: EditorDep, file_id: uuid.UUID, body: FileColor) -> File:
    """Choose the colour an object is shown in."""
    file = files.paint(db, access.project.id, file_id, body.color)
    return describe_files(db, [file])[0]


@router.put("/files/{file_id}/good", operation_id="chooseVersion")
def choose_version(db: Db, access: EditorDep, file_id: uuid.UUID, body: GoodVersion) -> File:
    """Choose the good version of a file: links give it, and the project shows it.

    It stays when newer versions are sent. In the trash, it leaves its place to the last one.
    """
    file = files.choose(db, access.project.id, file_id, body.number)
    return describe_files(db, [file])[0]


@router.put(f"{_VERSION}/side", operation_id="turnVersion")
def turn_version(
    db: Db, access: EditorDep, file_id: uuid.UUID, number: int, body: VersionSide
) -> File:
    """Lay an object on another side, for those who look at it. The file stays as it is.

    A new version starts on the side of the one before.
    """
    file = files.turn(db, access.project.id, file_id, number, body.side)
    return describe_files(db, [file])[0]


@router.put(f"{_VERSION}/sources", operation_id="setSources")
def set_sources(db: Db, access: EditorDep, file_id: uuid.UUID, number: int, body: Sources) -> File:
    """Say which versions a sliced file was made from."""
    sources = [(source.file_id, source.number) for source in body.sources]
    file = files.trace(db, access.project.id, file_id, number, sources)
    return describe_files(db, [file])[0]


@router.put(f"{_VERSION}/picture", operation_id="drawVersion", max_body_size=MAX_PIECE)
def draw_version(  # noqa: PLR0913, PLR0917 - one object, and what the browser says of it
    db: Db,
    access: EditorDep,
    file_id: uuid.UUID,
    number: int,
    drawing: Annotated[Drawing, Query()],
    body: Annotated[bytes, Body(media_type=_BYTES)],
) -> File:
    """Keep the picture of an object, as WebP or PNG, and its size.

    The server does not read geometry: the interface sends this the first time it shows an object.
    """
    file = files.draw(db, access.project, file_id, number, body, drawing)
    return describe_files(db, [file])[0]


@everywhere.get("/undrawn-files", operation_id="listUndrawnFiles")
def list_undrawn_files(db: Db, caller: CallerDep) -> list[UndrawnFile]:
    """The files without a picture, in the projects that the caller may change.

    An import or a program brings files that nobody looked at. The interface draws them one after
    the other, and sends their pictures.
    """
    return [
        UndrawnFile(
            project_id=project.id,
            project=project.title,
            file_id=file.id,
            name=file.name,
            number=version.number,
            size=version.size,
            color=file.color,
            side=version.side,
            plate=(plate := 1 if len((version.details or {}).get("plates", [])) > 1 else None),
            light=(plate or 0) in pictures.lights(version.id),
        )
        for version, file, project in projects.undrawn(db, caller.user)
    ]


@router.get(f"{_VERSION}/picture", operation_id="getVersionPicture", response_class=FileResponse)
def get_version_picture(
    access: ViewerDep,
    file_id: uuid.UUID,
    number: int,
    plate: Annotated[int | None, Query(description="A plate of a sliced file")] = None,
    photo: Annotated[int | None, Query(description="A photo that came with a 3MF")] = None,
) -> FileResponse:
    """The picture of an object or of a plate, or a photo that came with it."""
    path = files.picture(access.project, file_id, number, plate, photo)
    kind = "image/webp" if photo is None else "image/jpeg"
    return FileResponse(path, media_type=kind, headers=PICTURE_HEADERS)


@router.post(f"{_VERSION}/photos/{{photo}}", operation_id="takePhoto", status_code=_CREATED)
def take_photo(db: Db, access: EditorDep, file_id: uuid.UUID, number: int, photo: int) -> Photo:
    """Add a photo that came with a 3MF to those of the project. It is never there twice."""
    taken = files.take_photo(db, access.project, access.user, file_id, number, photo)
    return Photo.model_validate(taken)


@router.put(f"{_VERSION}/light", operation_id="lightenVersion", max_body_size=MAX_PIECE)
def lighten_version(  # noqa: PLR0913, PLR0917 - one copy, and what it is of
    db: Db,
    access: EditorDep,
    file_id: uuid.UUID,
    number: int,
    body: Annotated[bytes, Body(media_type=_BYTES)],
    plate: _PlateOr0 = 0,
) -> File:
    """Keep a light copy of a large object, for the screens that cannot afford the file.

    The interface makes it the first time it shows the object (docs/adr/0019).
    """
    file = files.lighten(access.project, file_id, number, plate, body)
    return describe_files(db, [file])[0]


@router.get(f"{_VERSION}/light", operation_id="getLightVersion", response_class=FileResponse)
def get_light_version(
    access: ViewerDep, file_id: uuid.UUID, number: int, plate: _PlateOr0 = 0
) -> FileResponse:
    """The light copy of an object: enough for a screen, not to print."""
    path = files.light_copy(files.version_of(access.project, file_id, number), plate)
    return FileResponse(path, media_type=_BYTES, headers=PICTURE_HEADERS)
