"""Files to send, and shortcuts to send them."""

import gzip
import hashlib
import io
import json
import struct
import time
import zipfile
from contextlib import suppress
from pathlib import Path
from typing import Any

import httpx2
from conftest import Browser
from PIL import Image

from slicebook.core.config import get_settings

CUBE = b"solid cube\nfacet normal 0 0 1\nendfacet\nendsolid cube\n"
TALLER = CUBE.replace(b"cube", b"taller")


def sha256(content: bytes) -> str:
    """The hash that the library should give."""
    return hashlib.sha256(content).hexdigest()


def folder(project: dict[str, Any]) -> Path:
    """Where a project is on the disk."""
    return get_settings().library_dir / project["folder"]


def manifest(project: dict[str, Any]) -> dict[str, Any]:
    """What _slicebook.json says."""
    path = folder(project) / "_slicebook.json"
    for _ in range(50):
        # The server may be writing it again in the background, and Windows then refuses to open it.
        with suppress(PermissionError):
            return json.loads(path.read_text(encoding="utf-8"))
        time.sleep(0.02)
    return json.loads(path.read_text(encoding="utf-8"))


def new_project(browser: Browser, title: str = "Desk lamp", **fields: object) -> dict[str, Any]:
    """Create a project."""
    answer = browser.send("POST", "/projects", {"title": title, **fields})
    assert answer.status_code == 201, answer.text
    return answer.json()


def light(points: int = 3, triangles: int = 1, colors: int = 0) -> bytes:
    """A light copy, as a browser writes one."""
    plain = struct.pack("<4s3I4f3f4xd", b"SLB1", points, triangles, colors, *[0.5] * 7, 2.0)
    plain += bytes(colors * 4) + bytes(points * 6)
    plain += bytes(-len(plain) % 4) + struct.pack(f"<{triangles * 3}I", *[0, 1, 2] * triangles)
    return gzip.compress(plain + (bytes(triangles) if colors > 1 else b""))


def reload(browser: Browser, project: dict[str, Any]) -> dict[str, Any]:
    """The project as it is now."""
    answer = browser.send("GET", f"/projects/{project['id']}")
    assert answer.status_code == 200, answer.text
    return answer.json()


def send_piece(browser: Browser, path: str, offset: int, piece: bytes) -> httpx2.Response:
    """Send a part of a file."""
    return browser.http.put(
        f"/api/v1{path}",
        params={"offset": offset},
        content=piece,
        headers={"Content-Type": "application/octet-stream"},
    )


def upload(browser: Browser, project: dict[str, Any], content: bytes, piece: int = 40) -> str:
    """Send a file in pieces, and return the identifier of the upload."""
    base = f"/projects/{project['id']}/uploads"
    answer = browser.send("POST", base, {"size": len(content)})
    assert answer.status_code == 201, answer.text
    upload_id = answer.json()["id"]
    step = max(piece, len(content) // 3)
    for start in range(0, len(content), step):
        sent = send_piece(browser, f"{base}/{upload_id}", start, content[start : start + step])
        assert sent.status_code == 200, sent.text
    return upload_id


def add_version(
    browser: Browser,
    project: dict[str, Any],
    name: str = "bracket.stl",
    content: bytes = CUBE,
    **fields: object,
) -> httpx2.Response:
    """Send a file and make it a version."""
    body = {"upload_id": upload(browser, project, content), "name": name, **fields}
    return browser.send("POST", f"/projects/{project['id']}/files", body)


def picture(size: tuple[int, int] = (64, 48), kind: str = "JPEG", **options: Any) -> bytes:
    """A photo."""
    content = io.BytesIO()
    Image.new("RGB", size, (200, 40, 30)).save(content, kind, **options)
    return content.getvalue()


def archive(**entries: bytes) -> bytes:
    """A ZIP, which is what a 3MF is."""
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as file:
        for name, data in entries.items():
            file.writestr(name, data)
    return content.getvalue()
