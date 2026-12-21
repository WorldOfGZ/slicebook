"""Version 1 of the public API, the only one the interface uses (docs/adr/0006)."""

from fastapi import APIRouter

from slicebook.api.v1 import health

router = APIRouter(prefix="/api/v1")
router.include_router(health.router)
