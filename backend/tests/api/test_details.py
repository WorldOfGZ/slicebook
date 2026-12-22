"""Details, pictures, colours and origins of files."""

import gzip
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from conftest import Browser
from library import (
    CUBE,
    add_version,
    archive,
    folder,
    light,
    manifest,
    new_project,
    picture,
    reload,
)
from metadata.test_readers import _bambu

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models import Analysis, FileVersion
from slicebook.services import analysis

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "snapmaker-orca-2.4.3.gcode"
SHAPE = {"x": 72, "y": 44, "z": 64, "volume": 39900}


def _read(browser: Browser, project: dict[str, Any], position: int = 0) -> dict[str, Any]:
    """The last version of a file, once the server has read it."""
    for _ in range(200):
        version = reload(browser, project)["files"][position]["versions"][-1]
        if version["analysis"] != "pending":
            return version
        time.sleep(0.05)
    raise AssertionError("never read")


def _draw(
    browser: Browser, project: dict[str, Any], file: dict[str, Any], **changed: object
) -> httpx2.Response:
    path = f"/api/v1/projects/{project['id']}/files/{file['id']}/versions/1/picture"
    query: Any = {**SHAPE, "scale": 0.25, "color": "#f0b010", **changed}
    headers = {"Content-Type": "application/octet-stream"}
    content = picture((640, 480), "PNG")
    return browser.http.put(path, params=query, content=content, headers=headers)


def _put(browser: Browser, path: str, content: bytes) -> httpx2.Response:
    headers = {"Content-Type": "application/octet-stream"}
    return browser.http.put(f"/api/v1{path}", content=content, headers=headers)


def test_a_sliced_file_gives_its_time_and_its_weight(admin: Browser) -> None:
    """In the background, and in the library as well."""
    project = new_project(admin)
    sent = add_version(admin, project, "plate.gcode", FIXTURE.read_bytes()).json()
    assert sent["versions"][0]["analysis"] in {"pending", "done"}
    before = reload(admin, project)["updated_at"]
    version = _read(admin, project)
    assert version["analysis"] == "done"
    assert version["details"]["printer"] == "Snapmaker U1"
    assert version["details"]["plates"][0]["seconds"] == 559
    assert reload(admin, project)["updated_at"] == before
    kept = manifest(project)["files"][0]["versions"][0]["details"]
    assert kept["plates"][0]["grams"] == 1.68


def test_the_plates_of_a_project_have_a_picture(admin: Browser) -> None:
    """The one of the slicer, which also stands for the project."""
    project = new_project(admin)
    file = add_version(admin, project, "plate.gcode.3mf", _bambu()).json()
    version = _read(admin, project)
    assert [plate["picture"] for plate in version["details"]["plates"]] == [True, False]
    path = f"/projects/{project['id']}/files/{file['id']}/versions/1/picture"
    answer = admin.send_raw(f"{path}?plate=1")
    assert answer.headers["Content-Type"] == "image/webp"
    assert admin.send("GET", f"{path}?plate=2").status_code == 404
    assert admin.send("GET", path).status_code == 404
    shown = admin.send("GET", "/projects").json()[0]["object"]
    assert shown == {"file_id": file["id"], "number": 1, "plate": 1, "picture": None}


def test_a_file_that_cannot_be_read_is_still_kept(admin: Browser) -> None:
    """It only has no details. A mesh is not read at all."""
    project = new_project(admin)
    trap = archive(**{"Metadata/slice_info.config": b"<!DOCTYPE a [<!ENTITY b 'c'>]><a/>"})
    file = add_version(admin, project, "trap.3mf", trap).json()
    version = _read(admin, project)
    assert (version["analysis"], version["details"]) == ("failed", None)
    path = f"/projects/{project['id']}/files/{file['id']}/versions/1/content"
    assert admin.send_raw(path).content == trap
    mesh = add_version(admin, project, "arm.stl").json()
    assert mesh["versions"][0]["analysis"] == "none"


def test_files_sent_before_are_read_too(admin: Browser) -> None:
    """After an update, everything that was there waits to be read."""
    project = new_project(admin)
    add_version(admin, project, "arm.stl")
    add_version(admin, project, "lost.gcode", FIXTURE.read_bytes())
    _read(admin, project, 1)
    (folder(project) / "lost.gcode" / "v001_lost.gcode").unlink()
    with open_database() as db:
        db.query(FileVersion).update({"analysis": Analysis.PENDING})
        db.commit()
        while analysis.read_next(db):
            pass
    kinds = [file["versions"][0]["analysis"] for file in reload(admin, project)["files"]]
    assert kinds == ["none", "failed"]


def test_a_large_object_has_a_light_copy(admin: Browser) -> None:
    """Made by a browser, then given to those that cannot afford the file."""
    project = new_project(admin)
    file = add_version(admin, project, "plate.gcode.3mf", _bambu()).json()
    _read(admin, project)
    path = f"/projects/{project['id']}/files/{file['id']}/versions/1/light"
    assert file["versions"][0]["light"] == []
    assert admin.send("GET", path).status_code == 404
    for plate, content in ((0, light()), (2, light(4, 2, colors=3))):
        kept = _put(admin, f"{path}?plate={plate}", content)
        assert kept.status_code == 200, kept.text
        given = admin.http.get(f"/api/v1{path}?plate={plate}")
        assert gzip.decompress(given.content) == gzip.decompress(content)
    (version,) = reload(admin, project)["files"][0]["versions"]
    assert version["light"] == [0, 2]
    assert _put(admin, f"{path}?plate=9", light()).status_code == 404


@pytest.mark.parametrize(
    "wrong",
    [
        b"not compressed",
        gzip.compress(b"short"),
        gzip.compress(b"x" * 200),
        light() + b"more",
        gzip.compress(gzip.decompress(light()) + b"more"),
        gzip.compress(gzip.decompress(light(points=2))),
        light(colors=300),
        # A point that is not a number.
        gzip.compress(
            gzip.decompress(light())[:16] + b"\x00\x00\xc0\x7f" + gzip.decompress(light())[20:]
        ),
        # It would fill the memory of the server.
        gzip.compress(bytes(40_000_000)),
    ],
)
def test_nothing_else_passes_for_a_light_copy(admin: Browser, wrong: bytes) -> None:
    """It is given to other people, on public pages too."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    path = f"/projects/{project['id']}/files/{file['id']}/versions/1/light"
    answer = _put(admin, path, wrong)
    assert (answer.status_code, answer.json()["code"]) == (422, "wrong_content")
    assert reload(admin, project)["files"][0]["versions"][0]["light"] == []


def test_the_browser_gives_the_picture_of_an_object(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """The first time an editor sees it. A viewer cannot."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    sliced = add_version(admin, project, "plate.gcode.3mf", _bambu()).json()
    _read(admin, project, 1)
    answer = _draw(admin, project, file)
    assert answer.status_code == 200, answer.text
    (version,) = answer.json()["versions"]
    assert version["shape"] == SHAPE
    drawn = version["picture"]
    assert (drawn["width"], drawn["height"], drawn["scale"]) == (640, 480, 0.25)
    path = f"/projects/{project['id']}/files/{file['id']}/versions/1/picture"
    assert admin.send_raw(path).content[8:12] == b"WEBP"
    # An object rather than a plate, whatever the order.
    shown = admin.send("GET", "/projects").json()[0]["object"]
    assert (shown["file_id"], shown["plate"], shown["picture"]) == (file["id"], None, drawn)
    assert sliced["id"] != file["id"]
    # A new version has no picture yet: the one before stands in for it.
    add_version(admin, project, content=CUBE + b" ")
    assert admin.send("GET", "/projects").json()[0]["object"] == shown

    guest = invite("guest", "viewer")
    member = {"username": "guest", "role": "editor"}
    admin.send("PUT", f"/projects/{project['id']}/members", member)
    assert _draw(guest, project, file).status_code == 403
    for wrong in ({"x": 0}, {"color": "red"}, {"scale": -1}):
        assert _draw(admin, project, file, **wrong).status_code == 422


def test_erasing_a_version_erases_its_pictures(admin: Browser) -> None:
    """Not before: it may come back from the trash."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    _draw(admin, project, file)
    path = f"/projects/{project['id']}/files/{file['id']}"
    admin.send("DELETE", path)
    entry = admin.send("GET", "/trash").json()[0]
    admin.send("POST", f"/trash/{entry['id']}/restore")
    assert reload(admin, project)["files"][0]["versions"][0]["shape"] == SHAPE
    assert admin.send_raw(f"{path}/versions/1/picture").status_code == 200
    admin.send("DELETE", path)
    admin.send("DELETE", "/trash")
    assert list(get_settings().pictures_dir.iterdir()) == []


def test_the_colour_of_a_file(admin: Browser) -> None:
    """The one of its filament."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    assert file["color"] is None
    path = f"/projects/{project['id']}/files/{file['id']}/color"
    assert admin.send("PUT", path, {"color": "#2f6f8f"}).json()["color"] == "#2f6f8f"
    assert manifest(project)["files"][0]["color"] == "#2f6f8f"
    assert admin.send("PUT", path, {"color": "blue"}).status_code == 422
    assert admin.send("PUT", path, {"color": None}).json()["color"] is None


def test_a_plate_says_which_versions_it_comes_from(admin: Browser) -> None:
    """Even if one of them is deleted, and comes back."""
    project = new_project(admin)
    arm = add_version(admin, project, "arm.stl").json()
    foot = add_version(admin, project, "foot.stl", CUBE + b" ").json()
    plate = add_version(admin, project, "plate.gcode", FIXTURE.read_bytes()).json()
    path = f"/projects/{project['id']}/files/{plate['id']}/versions/1/sources"
    sources = [{"file_id": file["id"], "number": 1} for file in (arm, foot)]
    answer = admin.send("PUT", path, {"sources": sources})
    assert answer.json()["versions"][0]["sources"] == sources
    kept = manifest(project)["files"][2]["versions"][0]["sources"]
    assert kept == [{"name": "arm.stl", "number": 1}, {"name": "foot.stl", "number": 1}]

    admin.send("DELETE", f"/projects/{project['id']}/files/{arm['id']}")
    assert _origins(admin, project) == sources[1:]
    entry = admin.send("GET", "/trash").json()[0]
    admin.send("POST", f"/trash/{entry['id']}/restore")
    assert _origins(admin, project) == sources

    itself = {"sources": [{"file_id": plate["id"], "number": 1}]}
    assert admin.send("PUT", path, itself).status_code == 422
    nowhere = {"sources": [{"file_id": str(uuid.uuid7()), "number": 1}]}
    assert admin.send("PUT", path, nowhere).status_code == 404


def _origins(browser: Browser, project: dict[str, Any]) -> list[dict[str, Any]]:
    files = reload(browser, project)["files"]
    return next(file for file in files if file["name"] == "plate.gcode")["versions"][0]["sources"]


@pytest.mark.parametrize("content", [b"", b"not a picture", picture((1700, 10), "PNG")])
def test_only_pictures_are_kept(admin: Browser, content: bytes) -> None:
    """Of a reasonable size."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    path = f"/api/v1/projects/{project['id']}/files/{file['id']}/versions/1/picture"
    query: Any = {**SHAPE, "scale": 0.25, "color": "#f0b010"}
    headers = {"Content-Type": "application/octet-stream"}
    answer = admin.http.put(path, params=query, content=content, headers=headers)
    assert answer.status_code == 422
