"""Version 1 of the public API, the only one the interface uses (docs/adr/0006)."""

from typing import Any

from fastapi import APIRouter, Depends

from slicebook.api.access import limit_requests, signed_in
from slicebook.api.v1 import (
    activity,
    articles,
    files,
    health,
    integrations,
    logs,
    me,
    photos,
    planned,
    printers,
    prints,
    projects,
    safety,
    search,
    session,
    settings,
    shares,
    sheets,
    trash,
    updates,
    users,
    waiting,
)
from slicebook.schemas.common import ApiError

_REFUSED: dict[int | str, dict[str, Any]] = {code: {"model": ApiError} for code in (401, 403, 429)}

# What a stranger can reach. Anything else belongs to the private router.
_public = APIRouter()
_public.include_router(session.public)
_public.include_router(session.guarded, responses=_REFUSED)

_private = APIRouter(dependencies=[Depends(signed_in)], responses=_REFUSED)
for part in (
    session.private,
    me.router,
    projects.router,
    projects.known,
    articles.router,
    files.router,
    files.everywhere,
    waiting.router,
    photos.router,
    prints.in_project,
    prints.router,
    planned.in_project,
    planned.router,
    sheets.router,
    trash.router,
    shares.router,
    search.router,
    users.router,
    settings.router,
    safety.router,
    updates.router,
    integrations.router,
    printers.router,
    activity.router,
    logs.router,
):
    _private.include_router(part)

router = APIRouter(prefix="/api/v1")
# Never limited: the container's own check must keep working under load.
router.include_router(health.router)
router.include_router(_public, dependencies=[Depends(limit_requests)])
router.include_router(_private, dependencies=[Depends(limit_requests)])
