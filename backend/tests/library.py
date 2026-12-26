"""Files to send, and shortcuts to send them."""

import errno
import gzip
import hashlib
import io
import json
import os
import struct
import time
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any

import httpx2
import pytest
from conftest import Browser
from PIL import Image
from sqlalchemy import select

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models import Setting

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


@contextmanager
def refused(name: str) -> Iterator[None]:
    """A NAS that keeps a file to itself: it is there, and nobody may even look at it."""
    look = Path.stat

    def refuse(path: Path, **options: Any) -> os.stat_result:
        if path.name == name:
            raise PermissionError(errno.EACCES, "refused", str(path))
        return look(path, **options)

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(Path, "stat", refuse)
        yield


@contextmanager
def denied(name: str, *, for_good: bool = False) -> Iterator[None]:
    """A network share whose client says from memory that a file is not there.

    This is what NFS does until someone lists the folder, unless the share is broken for good.
    """
    look, remove, listing = Path.stat, Path.unlink, os.listdir
    asked = False

    def deny(path: Path) -> None:
        if path.name == name and not asked:
            raise FileNotFoundError(errno.ENOENT, "from memory", str(path))

    def stat(path: Path, **options: Any) -> os.stat_result:
        deny(path)
        return look(path, **options)

    def unlink(path: Path, **options: Any) -> None:
        deny(path)
        remove(path, **options)

    def listdir(path: Path) -> list[str]:
        nonlocal asked
        names = listing(path)
        asked = asked or (name in names and not for_good)
        return names

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(Path, "stat", stat)
        patched.setattr(Path, "unlink", unlink)
        patched.setattr(os, "listdir", listdir)
        yield


def new_project(browser: Browser, title: str = "Desk lamp", **fields: object) -> dict[str, Any]:
    """Create a project."""
    answer = browser.send("POST", "/projects", {"title": title, **fields})
    assert answer.status_code == 201, answer.text
    return answer.json()


def allow_sharing(allowed: bool | None = True) -> None:
    """What an administrator says of public links, or not yet."""
    with open_database() as db:
        row = db.scalar(select(Setting).where(Setting.key == "public_sharing"))
        if row is None:
            row = Setting(key="public_sharing", value=None)
            db.add(row)
        row.value = allowed
        db.commit()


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


def plate_of(*objects: tuple[str, float], printer: str = "Voron 2.4") -> bytes:
    """A G-code for Klipper with these objects, a name and a weight, side by side on the bed.

    It takes an hour, and a gram is 100 mm of filament.
    """
    labels = [
        f"{name.replace(' ', '_')}.stl_id_{at}_copy_0" for at, (name, _grams) in enumerate(objects)
    ]
    lines = ["; generated by OrcaSlicer 2.5.4 on 2026-12-01 at 10:00:00 UTC"]
    for at, label in enumerate(labels):
        corners = [[at * 20, 10], [at * 20 + 15, 10], [at * 20 + 15, 25], [at * 20, 10]]
        lines.append(f"EXCLUDE_OBJECT_DEFINE NAME={label} CENTER={at * 20},10 POLYGON={corners}")
    lines.append("M83")
    # In two layers, and a movement that lays nothing down.
    for _layer in range(2):
        for at, (label, (name, grams)) in enumerate(zip(labels, objects, strict=True)):
            lines += [
                f"; printing object {name}.stl id:{at} copy 0",
                f"EXCLUDE_OBJECT_START NAME={label}",
                "G1 X10 Y10 F9000",
                f"G1 X20 Y10 E{grams * 50}",
                f"EXCLUDE_OBJECT_END NAME={label}",
                f"; stop printing object {name}.stl id:{at} copy 0",
            ]
    whole = sum(grams for _name, grams in objects)
    lines += [
        f"; filament used [mm] = {whole * 100}",
        f"; filament used [g] = {whole}",
        "; estimated printing time (normal mode) = 1h 0m 0s",
        "; printable_area = 0x0,200x0,200x200,0x200",
        "; filament_type = PLA",
        *([f"; printer_model = {printer}"] if printer else []),
    ]
    return "\n".join(lines).encode()


def archive(**entries: bytes) -> bytes:
    """A ZIP, which is what a 3MF is."""
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as file:
        for name, data in entries.items():
            file.writestr(name, data)
    return content.getvalue()
