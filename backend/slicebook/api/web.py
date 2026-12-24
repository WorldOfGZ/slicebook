"""Deliver the two built frontends.

- ``static/app``: the interface, behind authentication, served at ``/``.
- ``static/share``: the public share page. Its HTML, scripts, styles and data all live under
  ``/s/``, so a proxy can open that prefix alone and protect everything else (docs/adr/0008).
"""

import os
import re
from contextlib import suppress
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.types import Scope

from slicebook.api.access import Db
from slicebook.core.errors import AppError
from slicebook.core.http import READER_SECURITY_POLICY, SHARE_PREFIX, BuildMiddleware
from slicebook.services import shares

# Asset names contain a hash of their content, so they never change.
_IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}
_READER = "reader.worker-"
# HTML must be revalidated, or browsers keep pointing at assets of the previous version.
_REVALIDATE = {"Cache-Control": "no-cache"}
# The script that starts a page. Its name changes with anything that the page is made of.
_START = re.compile(r'<script type="module"[^>]* src="[^"]*/assets/([^"/]+)"')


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
        if Path(full_path).name.startswith(_READER):
            response.headers["Content-Security-Policy"] = READER_SECURITY_POLICY
        return response


def _built_file(app_dir: Path, name: str) -> Path | None:
    """A file of the interface build (icon, manifest, font licence), never one outside it."""
    with suppress(ValueError, OSError):  # Some names cannot be the one of a file.
        candidate = (app_dir / name).resolve()
        if candidate.is_relative_to(app_dir.resolve()) and candidate.is_file():
            return candidate
    return None


def _build(page: Path) -> str | None:
    found = _START.search(page.read_text(encoding="utf-8")) if page.is_file() else None
    return found[1] if found else None


def install_frontends(app: FastAPI, static_dir: Path) -> None:
    """Serve the frontends found in ``static_dir``. Call it after every API router."""
    app_dir, share_dir = static_dir / "app", static_dir / "share"
    app.mount("/s/assets", _HashedAssets(directory=share_dir / "assets"), name="share-assets")
    app.mount("/assets", _HashedAssets(directory=app_dir / "assets"), name="app-assets")
    builds = {
        "/api/": _build(app_dir / "index.html"),
        SHARE_PREFIX: _build(share_dir / "index.html"),
    }
    app.add_middleware(BuildMiddleware, builds={at: one for at, one in builds.items() if one})
    pages = APIRouter(include_in_schema=False)

    @pages.api_route("/s/{path:path}", methods=["GET", "HEAD"])
    def share_page(db: Db, path: str) -> FileResponse:
        # The same page for every link: one that does not work only differs by its status.
        try:
            shares.find(db, path)
            status = 200
        except AppError:
            status = 404
        return FileResponse(share_dir / "index.html", status_code=status, headers=_REVALIDATE)

    @pages.post("/shared")
    def shared() -> RedirectResponse:
        # The browser takes what a phone shares before it leaves (docs/adr/0034). It may have lost
        # the script that does it: the home page then says to share again. Nothing is read here.
        return RedirectResponse("/?shared", status_code=303)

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
