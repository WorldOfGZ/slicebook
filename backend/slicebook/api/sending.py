"""Where a slicer sends what it has just sliced, as it would to OctoPrint (docs/adr/0044).

Under /s/ like everything that has no session: a proxy that asks people to sign in lets it through
(docs/adr/0008). It takes files, and nothing that would start a print.
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Security, status
from fastapi.responses import RedirectResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel
from starlette.requests import ClientDisconnect

from slicebook.api.access import Db
from slicebook.core import crypto, limits
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.forms import Form, Malformed, boundary_of
from slicebook.core.http import client_address
from slicebook.models import Upload
from slicebook.services import sending, tokens, uploads
from slicebook.storage import staging

router = APIRouter(prefix="/s/send", tags=["slicers"])

# The limit is the one of the instance, checked as soon as the size is announced.
_WHOLE = 1 << 40
_BLOCK = 1024 * 1024
_FORM: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {"type": "string", "format": "binary"},
                        "print": {
                            "type": "string",
                            "description": "Refused when it is `true`: nothing is ever printed",
                        },
                    },
                }
            }
        },
    }
}
Key = Annotated[
    str | None,
    Security(APIKeyHeader(name="X-Api-Key", auto_error=False, description="Personal token")),
]


class Host(BaseModel):
    """What slicers read to know that somebody is there."""

    api: str = "0.1"
    server: str = "Slicebook"


class Sent(BaseModel):
    """What slicers read once a file has arrived."""

    done: bool = True


def _sender(db: Db, key: Key) -> sending.Sender:
    """Who sends. Only a token counts here: a page of another site could use a cookie."""
    limits.requests.take(
        crypto.fingerprint("limit", key) if key else limits.address_key(client_address.get())
    )
    token = tokens.find(db, key) if key else None
    if token is None:
        if key:
            limits.requests.take(limits.address_key(client_address.get()))
        raise AppError(ErrorCode.SIGNED_OUT, "Unknown, expired or revoked token", 401)
    return sending.sender(db, token)


Sender = Annotated[sending.Sender, Depends(_sender)]


@router.get("", include_in_schema=False)
@router.get("/", include_in_schema=False)
def open_the_interface() -> RedirectResponse:
    """Slicers show the page of a printer in a tab of their own."""
    return RedirectResponse("/")


@router.get("/api/version", operation_id="greetSlicer")
def greet_slicer(_by: Sender) -> Host:
    """What the Test button of a slicer asks for."""
    return Host()


@router.post(
    "/api/files/local",
    operation_id="sendFromSlicer",
    status_code=status.HTTP_201_CREATED,
    max_body_size=_WHOLE,
    openapi_extra=_FORM,
)
async def send_from_slicer(request: Request, db: Db, by: Sender) -> Sent:
    """Take a file. It waits for a project, unless the token is limited to one."""
    announced = request.headers.get("content-length", "")
    if not announced.isdecimal():
        raise AppError(ErrorCode.INVALID_REQUEST, "The size of the file is not announced", 411)
    with _said():
        boundary = boundary_of(request.headers.get("content-type", ""))
    # The form is hardly larger than its file.
    upload = await asyncio.to_thread(sending.start, db, by, int(announced))
    try:
        name = await _receive(request, upload, boundary)
        await asyncio.to_thread(sending.finish, db, by, upload, name)
    except BaseException:
        await asyncio.shield(asyncio.to_thread(_give_up, db, upload))
        raise
    return Sent()


def _give_up(db: Db, upload: Upload) -> None:
    db.rollback()
    if (left := db.get(Upload, upload.id)) is not None:
        uploads.cancel(db, left)


@contextmanager
def _said() -> Iterator[None]:
    """A refusal that says what went wrong, and repeats nothing of what was sent."""
    try:
        yield
    except Malformed as exc:
        raise AppError(ErrorCode.INVALID_REQUEST, str(exc), 422) from exc
    except ClientDisconnect as exc:
        raise AppError(ErrorCode.INVALID_REQUEST, "The file stopped on its way", 400) from exc


async def _receive(request: Request, upload: Upload, boundary: bytes) -> str:
    """Write the file on the disk while it arrives, and return its name."""
    pieces = bytearray()
    form = Form(boundary, pieces.extend)
    with _said():
        async for data in request.stream():
            form.feed(data)
            if _wants_to_print(form):
                # Read to the end all the same: a slicer only shows the answer after that.
                pieces.clear()
            elif len(pieces) >= _BLOCK:
                await asyncio.to_thread(staging.append, upload.id, bytes(pieces))
                pieces.clear()
    if _wants_to_print(form):
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "Slicebook keeps files and never starts a print. Choose Upload, without printing",
            409,
        )
    if not form.done or not form.filename:
        raise AppError(ErrorCode.INVALID_REQUEST, "No file, or only a part of it", 422)
    if pieces:
        await asyncio.to_thread(staging.append, upload.id, bytes(pieces))
    return form.filename


def _wants_to_print(form: Form) -> bool:
    return form.fields.get("print", "").strip().lower() == "true"
