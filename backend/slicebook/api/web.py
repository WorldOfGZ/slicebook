"""Deliver the two built frontends.

- ``static/app``: the interface, behind authentication, served at ``/``.
- ``static/share``: the public share page. Its HTML, scripts, styles and data all live under
  ``/s/``, so a proxy can open that prefix alone and protect everything else (docs/adr/0008).
"""

import os
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.types import Scope

# Asset names contain a hash of their content, so they never change.
_IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}
# HTML must be revalidated, or browsers keep pointing at assets of the previous version.
_REVALIDATE = {"Cache-Control": "no-cache"}


class _HashedAssets(StaticFiles):
    def file_response(
        self,
        full_path: str | os.PathLike[str],
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers.update(_IMMUTABLE)
        return response


def _built_file(app_dir: Path, name: str) -> Path | None:
    """A file of the interface build (icon, manifest, font licence), never one outside it."""
    candidate = (app_dir / name).resolve()
    if candidate.is_relative_to(app_dir.resolve()) and candidate.is_file():
        return candidate
    return None


def install_frontends(app: FastAPI, static_dir: Path) -> None:
    """Serve the frontends found in ``static_dir``. Call it after every API router."""
    app_dir, share_dir = static_dir / "app", static_dir / "share"
    app.mount("/s/assets", _HashedAssets(directory=share_dir / "assets"), name="share-assets")
    app.mount("/assets", _HashedAssets(directory=app_dir / "assets"), name="app-assets")
    pages = APIRouter(include_in_schema=False)

    @pages.api_route("/s/{path:path}", methods=["GET", "HEAD"])
    def share_page(path: str) -> FileResponse:
        # Share links arrive with milestone 6. Until then every link is unknown, and an unknown
        # link answers exactly like an expired or revoked one.
        return FileResponse(share_dir / "index.html", status_code=404, headers=_REVALIDATE)

    @pages.api_route("/{path:path}", methods=["GET", "HEAD"])
    def interface(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404)
        if found := _built_file(app_dir, path):
            return FileResponse(found, headers=_REVALIDATE)
        if "." in path.rsplit("/", 1)[-1]:
            raise HTTPException(404)
        return FileResponse(app_dir / "index.html", headers=_REVALIDATE)

    app.include_router(pages)
