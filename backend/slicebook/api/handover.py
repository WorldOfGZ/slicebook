"""Where a slicer fetches a file, under /s/ like everything that has no session.

A proxy that asks people to sign in lets /s/ through (docs/adr/0008): it would answer a slicer
with its own page anywhere else. The address holds a secret: core/http.py keeps it out of the logs.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from slicebook.api.access import Db, limit_requests
from slicebook.services import handovers

router = APIRouter(prefix="/s/open", tags=["public"], dependencies=[Depends(limit_requests)])


@router.get("/{secret}/{name}", operation_id="collectVersion", response_class=FileResponse)
def collect_version(db: Db, secret: str, name: str) -> FileResponse:
    """The file of a handover. Slicers read its kind in the address, hence the name."""
    path, known_as = handovers.collect(db, secret)
    # Some slicers only read this simple form, which is why the name is in plain letters.
    headers = {
        "Cache-Control": "no-store",
        "Content-Disposition": f'attachment; filename="{known_as}"',
    }
    return FileResponse(path, media_type="application/octet-stream", headers=headers)
