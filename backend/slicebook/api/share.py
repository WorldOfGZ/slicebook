"""What public links give, all of it under /s/ (docs/adr/0008).

No cookie, no account, and one answer for every link that does not work. The address of a link
holds its secret: core/http.py keeps it out of the logs.
"""

import os
import re
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from slicebook.api.access import Db, limit_guesses, limit_requests
from slicebook.api.v1.files import disposition
from slicebook.core import crypto
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import FileVersion, ProjectFile
from slicebook.models import Share as Entry
from slicebook.schemas.shapes import Shape
from slicebook.schemas.shares import (
    Key,
    PublicFile,
    PublicLink,
    PublicNote,
    PublicPhoto,
    PublicPlate,
    PublicView,
    Unlock,
)
from slicebook.services import archives, changes, files, instance, photos, shares
from slicebook.storage import pictures

router = APIRouter(prefix="/s/{secret}", tags=["public"], dependencies=[Depends(limit_requests)])
PageKey = Annotated[
    str | None, Header(alias="X-Share-Key", max_length=200, description="From unlock")
]
ItemKey = Annotated[str | None, Query(max_length=200, description="From the page, for this item")]
_NO_STORE = {"Cache-Control": "no-store"}
_NO_DATE = "Tue, 01 Jan 1980 00:00:00 GMT"
# What follows the start of a file, which was counted.
_REST = re.compile(r"bytes=[1-9][0-9]*-[0-9]*")


class _Undated(FileResponse):
    """A file, without telling when it was added: a visitor would learn when someone was at work."""

    def set_stat_headers(self, stat_result: os.stat_result) -> None:
        """A tag that nobody can turn into a date still lets a browser go on with a download."""
        seen = f"{self.path}:{stat_result.st_mtime_ns}:{stat_result.st_size}"
        self.headers["etag"] = f'"{crypto.fingerprint("tag", seen)[:32]}"'
        self.headers["last-modified"] = _NO_DATE
        super().set_stat_headers(stat_result)


def _describe(share: Entry, key: str | None, file: ProjectFile, version: FileVersion) -> PublicFile:
    details, label = version.details or {}, shares.label(share, file.id)
    return PublicFile(
        id=label,
        key=shares.key_for(share, key, label),
        name=file.name,
        role=file.role.value,
        size=version.size,
        color=file.color,
        side=version.side,
        shape=Shape.model_validate(version.shape) if version.shape else None,
        picture=version.picture is not None,
        light=pictures.lights(version.id),
        plates=[
            PublicPlate(
                number=plate["number"],
                name=plate["name"],
                seconds=plate["seconds"],
                grams=plate["grams"],
                filaments=sorted({one["type"] for one in plate["filaments"] if one["type"]}),
                picture=plate["picture"],
            )
            for plate in details.get("plates", [])
        ],
    )


@router.get("/data", operation_id="openShare")
def open_share(db: Db, secret: str, key: PageKey = None) -> PublicView:
    """What the public page shows."""
    share, project, shown = shares.find(db, secret)
    shares.check_key(share, key)
    alone = share.version_id is not None
    extras = share.extras and not alone
    return PublicView(
        title=shown[0][0].name if alone else project.title,
        description="" if alone else project.description,
        # Whatever is shown: a licence often asks to name who made it.
        designer=project.designer,
        license=project.license,
        origin=project.origin,
        first=next(
            (shares.label(share, file.id) for file, _ in shown if file.id == project.cover), None
        ),
        files=[_describe(share, key, file, version) for file, version in shown],
        notes=[PublicNote(title=note.title, content=note.content) for note in project.notes]
        if extras
        else [],
        photos=[
            PublicPhoto(
                id=shares.label(share, photo.id),
                key=shares.key_for(share, key, shares.label(share, photo.id)),
                caption=photo.caption,
                width=photo.width,
                height=photo.height,
                framing=photo.framing,
            )
            for photo in shares.photos_of(share, project)
        ],
        links=[PublicLink(title=link.title, url=link.url) for link in project.links]
        if extras
        else [],
        contact=instance.read(db).contact,
        key=shares.key_for(share, key, shares.ARCHIVE),
    )


@router.post("/unlock", operation_id="unlockShare", dependencies=[Depends(limit_guesses)])
def unlock_share(db: Db, secret: str, body: Unlock) -> Key:
    """Exchange the password of a link for a key that opens its page."""
    share, _project, _shown = shares.find(db, secret)
    return Key(key=shares.unlock(share, body.password))


@router.get("/files/{file}", operation_id="getSharedFile", response_class=FileResponse)
def get_shared_file(  # noqa: PLR0913, PLR0917 - a file and how it is asked for
    request: Request,
    db: Db,
    secret: str,
    file: str,
    key: ItemKey = None,
    view: Annotated[bool, Query(description="To show it on the page: not a download")] = False,
) -> FileResponse:
    """A copy of a file, without what it says about people."""
    share, project, shown = shares.find(db, secret)
    shares.check_key(share, key, file)
    found, version = shares.pick(share, shown, file)
    path = shares.copy_of(project, found, version)
    # A browser that goes on with a download asks for the rest: it counts once.
    if not view and not _REST.fullmatch(request.headers.get("range", "")):
        shares.count_download(db, share)
    headers = {**_NO_STORE, "Content-Disposition": disposition(found.name)}
    return _Undated(path, media_type="application/octet-stream", headers=headers)


@router.get("/picture/{file}", operation_id="getSharedPicture", response_class=FileResponse)
def get_shared_picture(
    db: Db, secret: str, file: str, key: ItemKey = None, plate: int | None = None
) -> FileResponse:
    """The picture of an object, or of a plate."""
    share, _project, shown = shares.find(db, secret)
    shares.check_key(share, key, file)
    _file, version = shares.pick(share, shown, file)
    path = pictures.drawn(version.id) if plate is None else pictures.plate(version.id, plate)
    return _picture(path.is_file(), str(path), "image/webp")


@router.get("/light/{file}", operation_id="getSharedLight", response_class=FileResponse)
def get_shared_light(
    db: Db,
    secret: str,
    file: str,
    key: ItemKey = None,
    plate: Annotated[int, Query(ge=0)] = 0,
) -> FileResponse:
    """The light copy of an object, which holds a shape and colours, and nothing else."""
    share, _project, shown = shares.find(db, secret)
    shares.check_key(share, key, file)
    _file, version = shares.pick(share, shown, file)
    path = files.light_copy(version, plate)
    return _Undated(path, media_type="application/octet-stream", headers=_NO_STORE)


@router.get("/photo/{photo}", operation_id="getSharedPhoto", response_class=FileResponse)
def get_shared_photo(
    db: Db, secret: str, photo: str, key: ItemKey = None, small: bool = False
) -> FileResponse:
    """A photo."""
    share, project, _shown = shares.find(db, secret)
    shares.check_key(share, key, photo)
    for one in shares.photos_of(share, project):
        if shares.label(share, one.id) == photo:
            path = photos.preview(project, one.id) if small else photos.content(project, one.id)
            return _picture(True, str(path), "image/jpeg")
    return _picture(False, "", "")


def _picture(known: bool, path: str, kind: str) -> FileResponse:
    if not known:
        raise AppError(ErrorCode.NOT_FOUND, "No picture", 404)
    return _Undated(path, media_type=kind, headers=_NO_STORE)


@router.get("/all", operation_id="getSharedArchive", response_class=StreamingResponse)
def get_shared_archive(
    db: Db,
    secret: str,
    key: ItemKey = None,
    view: Annotated[bool, Query(description="Only to know whether it can be had")] = False,
) -> Response:
    """Every file in one archive. Counts as one download."""
    share, project, shown = shares.find(db, secret)
    shares.check_key(share, key, shares.ARCHIVE)
    # Made before the first byte is sent: a failure is then still an error, not a broken archive.
    contents = list(shares.everything(project, shown))
    if view:
        return Response(status_code=204, headers=_NO_STORE)
    shares.count_download(db, share)
    # A link to one file does not tell which project it is from.
    # And the number of a folder, that another one has the same title.
    name = contents[0][0] if share.version_id else changes.folder_name(project.title)
    return StreamingResponse(
        archives.stream(contents),
        media_type="application/zip",
        headers={**_NO_STORE, "Content-Disposition": disposition(f"{name}.zip")},
    )
