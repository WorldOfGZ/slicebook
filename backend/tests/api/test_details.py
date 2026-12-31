"""Details, pictures, colours and origins of files."""

import gzip
import shutil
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
    upload,
)
from metadata.test_cad import part
from metadata.test_readers import MODEL_PHOTO, _bambu
from sqlalchemy import select

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.metadata.details import Details
from slicebook.models import Analysis, FileVersion
from slicebook.services import analysis
from slicebook.storage import pictures

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
FIXTURE = FIXTURES / "snapmaker-orca-2.4.3.gcode"
BROKEN = archive(**{"Metadata/project_settings.config": b"{"})
SHAPE = {"x": 72, "y": 44, "z": 64, "volume": 39900}


def _read(browser: Browser, project: dict[str, Any], position: int = 0) -> dict[str, Any]:
    """The last version of a file, once the server has read it."""
    for _ in range(200):
        version = reload(browser, project)["files"][position]["versions"][-1]
        if version["analysis"] != "pending":
            return version
        time.sleep(0.05)
    raise AssertionError("never read")


def _read_in_the_library(project: dict[str, Any], position: int = 0) -> dict[str, Any]:
    """What the library says of the last version of a file. It is written after the database."""
    for _ in range(200):
        if details := manifest(project)["files"][position]["versions"][-1]["details"]:
            return details
        time.sleep(0.05)
    raise AssertionError("never written")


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
    assert _read_in_the_library(project)["plates"][0]["grams"] == 1.68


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


def test_a_photo_that_came_with_a_model_joins_those_of_the_project(admin: Browser) -> None:
    """Once, however many times it is chosen. It can then stand for the project."""
    project = new_project(admin)
    photos = {f"{MODEL_PHOTO}.webp": picture((60, 80), "WEBP"), f"{MODEL_PHOTO}.jpg": picture()}
    file = add_version(admin, project, "Gingerbread man.3mf", _bambu(**photos)).json()
    assert _read(admin, project)["details"]["photos"] == 2
    version = f"/projects/{project['id']}/files/{file['id']}/versions/1"
    shown = admin.send_raw(f"{version}/picture?photo=1")
    assert (shown.headers["Content-Type"], shown.content[:2]) == ("image/jpeg", b"\xff\xd8")
    assert admin.send("GET", f"{version}/picture?photo=3").status_code == 404
    assert admin.send("POST", f"{version}/photos/3").status_code == 404
    assert reload(admin, project)["photos"] == []

    answer = admin.send("POST", f"{version}/photos/1")
    assert answer.status_code == 201, answer.text
    photo = answer.json()
    assert (photo["caption"], photo["width"], photo["height"]) == ("Gingerbread man", 60, 80)
    assert admin.send("POST", f"{version}/photos/1").json()["id"] == photo["id"]
    other = admin.send("POST", f"{version}/photos/2").json()
    kept = [one["id"] for one in reload(admin, project)["photos"]]
    assert sorted(kept) == sorted([photo["id"], other["id"]])

    admin.send("PUT", f"/projects/{project['id']}/cover", {"item_id": photo["id"]})
    assert admin.send("GET", "/projects").json()[0]["cover"] == photo["id"]
    # A photo like the others: it stays when its file goes, and the library has it.
    admin.send("DELETE", f"/projects/{project['id']}/files/{file['id']}")
    assert (folder(project) / "_attachments" / "photo.jpg").is_file()
    assert manifest(project)["cover"] == {"photo": "photo.jpg"}


def test_someone_who_only_looks_takes_no_photo(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """They see those of the file."""
    project = new_project(admin)
    content = _bambu(**{f"{MODEL_PHOTO}.jpg": picture()})
    file = add_version(admin, project, "man.3mf", content).json()
    _read(admin, project)
    guest, seen = invite("guest"), {"username": "guest", "role": "viewer"}
    admin.send("PUT", f"/projects/{project['id']}/members", seen)
    version = f"/projects/{project['id']}/files/{file['id']}/versions/1"
    assert guest.send_raw(f"{version}/picture?photo=1").status_code == 200
    assert guest.send("POST", f"{version}/photos/1").status_code == 403


def test_photos_that_the_reader_did_not_leave_are_not_announced(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file may have taken the process that reads it."""
    lie = Details(photos=2).model_dump_json()
    monkeypatch.setattr("slicebook.services.isolated.run", lambda *_all, **_named: lie)
    project = new_project(admin)
    add_version(admin, project, "man.3mf", _bambu())
    assert _read(admin, project)["details"]["photos"] == 0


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
        db.query(FileVersion).update({"analysis": Analysis.PENDING, "details": None})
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


def test_the_files_that_nobody_looked_at(admin: Browser, invite: Callable[..., Browser]) -> None:
    """A browser draws them: only those that it can read, in the projects one may change."""

    def undrawn(browser: Browser = admin) -> list[tuple[str, int]]:
        answer = browser.send("GET", "/undrawn-files")
        assert answer.status_code == 200, answer.text
        return [(one["name"], one["number"]) for one in answer.json()]

    project = new_project(admin)
    arm = add_version(admin, project, "Arm.STL").json()
    add_version(admin, project, "readme.txt", b"PLA")
    add_version(admin, project, "body.step", b"ISO-10303-21;")
    # Its slicer gave a picture of the first plate. The same project without any has to be drawn.
    add_version(admin, project, "plates.3mf", _bambu())
    add_version(admin, project, "plate.gcode.3mf", _bambu(**{"Metadata/plate_1.png": None}))
    bare = _bambu(**{"Metadata/plate_1.png": None})
    add_version(admin, project, "bare.3mf", bare)
    for position in (3, 4, 5):
        assert _read(admin, project, position)["analysis"] == "done"
    assert undrawn() == [("Arm.STL", 1), ("bare.3mf", 1)]
    first, second = admin.send("GET", "/undrawn-files").json()
    assert first == {
        "project_id": project["id"],
        "project": "Desk lamp",
        "file_id": arm["id"],
        "name": "Arm.STL",
        "number": 1,
        "size": len(CUBE),
        "color": None,
        "side": 0,
        "plate": None,
        "light": False,
    }
    # The first of its two plates stands for it, and may have a light copy.
    assert (second["plate"], second["light"]) == (1, False)
    path = f"/projects/{project['id']}/files/{second['file_id']}/versions/1/light?plate=1"
    assert _put(admin, path, light()).status_code == 200
    assert admin.send("GET", "/undrawn-files").json()[1]["light"] is True

    # The picture of an older version does not show the one that stands for the file.
    assert _draw(admin, project, arm).status_code == 200
    assert undrawn() == [("bare.3mf", 1)]
    add_version(admin, project, "Arm.STL", CUBE + b" ")
    assert undrawn() == [("Arm.STL", 2), ("bare.3mf", 1)]
    admin.send("PUT", f"/projects/{project['id']}/files/{arm['id']}/good", {"number": 1})
    assert undrawn() == [("bare.3mf", 1)]

    # Those who cannot send a picture have nothing to draw.
    member, viewer = invite("member"), invite("viewer", "viewer")
    assert undrawn(member) == []
    for role, expected in (("viewer", 0), ("editor", 1)):
        for username in ("member", "viewer"):
            body = {"username": username, "role": role}
            admin.send("PUT", f"/projects/{project['id']}/members", body)
        assert len(undrawn(member)) == expected
        assert undrawn(viewer) == []


def test_pictures_that_are_gone_are_made_again(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A copy of the database that was put back says that they exist, and does not hold them."""
    project = new_project(admin)
    arm = add_version(admin, project, "arm.stl").json()
    add_version(admin, project, "plate.gcode.3mf", _bambu())
    kept = add_version(admin, project, "kept.stl").json()
    _read(admin, project, 1)
    assert _draw(admin, project, arm).status_code == 200
    assert _draw(admin, project, kept).status_code == 200
    versions = [one["versions"][0] for one in reload(admin, project)["files"]]
    root = get_settings().pictures_dir
    with open_database() as db:
        for file in reload(admin, project)["files"][:2]:
            found = db.query(FileVersion).filter_by(file_id=uuid.UUID(file["id"])).one()
            shutil.rmtree(root / found.id.hex)
        (root / "not a version").mkdir()
        with monkeypatch.context() as patch:
            # Nobody knows: nothing is forgotten.
            patch.setattr(Path, "iterdir", _refuse)
            analysis.catch_up(db)
        assert reload(admin, project)["files"][0]["versions"] == [versions[0]]
        analysis.catch_up(db)
    analysis.wake()
    _read(admin, project, 1)
    now = [one["versions"][0] for one in reload(admin, project)["files"]]
    # A browser draws the first one, the server read the second one, and the third one was there.
    assert now == [{**versions[0], "picture": None}, versions[1], versions[2]]
    assert [one["name"] for one in admin.send("GET", "/undrawn-files").json()] == ["arm.stl"]
    path = f"/projects/{project['id']}/files/{reload(admin, project)['files'][1]['id']}"
    assert admin.send_raw(f"{path}/versions/1/picture?plate=1").status_code == 200


def _refuse(_path: Path) -> None:
    raise PermissionError


def test_the_file_of_a_cad_program_shows_its_preview(admin: Browser) -> None:
    """It stands for the project, and says what it is made of. Its exports are tied to it."""
    project = new_project(admin)
    source = add_version(admin, project, "MAT.SLDPRT", part()).json()
    assert (source["role"], source["cleaned"]) == ("source", False)
    version = _read(admin, project)
    assert (version["analysis"], version["details"]["material"]) == ("done", "POLYURETHANE (11671)")
    path = f"/projects/{project['id']}/files/{source['id']}/versions/1/picture?plate=1"
    assert admin.send_raw(path).headers["Content-Type"] == "image/webp"
    shown = admin.send("GET", "/projects").json()[0]["object"]
    assert (shown["file_id"], shown["plate"]) == (source["id"], 1)
    mesh = add_version(admin, project, "MAT.stl").json()
    sources = {"sources": [{"file_id": source["id"], "number": 1}]}
    path = f"/projects/{project['id']}/files/{mesh['id']}/versions/1/sources"
    answer = admin.send("PUT", path, sources)
    assert answer.json()["versions"][0]["sources"] == sources["sources"]
    # What it says of people is in the file, and nowhere else.
    assert "Someone" not in str(reload(admin, project))
    assert "Someone" not in str(manifest(project))


def test_an_object_is_laid_on_another_side(admin: Browser, invite: Callable[..., Browser]) -> None:
    """For everyone who looks at it. The file does not change, and its picture says how it lay."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    path = f"/projects/{project['id']}/files/{file['id']}"

    def sides(answer: httpx2.Response) -> list[int]:
        assert answer.status_code < 300, answer.text
        return [version["side"] for version in answer.json()["versions"]]

    assert file["versions"][0]["side"] == 0
    assert _draw(admin, project, file).json()["versions"][0]["picture"]["side"] == 0
    assert sides(admin.send("PUT", f"{path}/versions/1/side", {"side": 1})) == [1]
    assert _draw(admin, project, file, side=1).json()["versions"][0]["picture"]["side"] == 1
    # The next one comes from the same program, until someone exports it the right way up.
    assert sides(add_version(admin, project, content=CUBE + b" ")) == [1, 1]
    turned = admin.send("PUT", f"{path}/versions/2/side", {"side": 0})
    assert sides(turned) == [1, 0]
    assert turned.json()["versions"][0]["sha256"] == file["versions"][0]["sha256"]
    kept = manifest(project)["files"][0]["versions"]
    assert [version["side"] for version in kept] == [1, 0]
    # An old one that is restored lies as it did.
    assert sides(admin.send("POST", f"{path}/versions/1/restore")) == [1, 0, 1]
    for wrong in (-1, 6):
        assert admin.send("PUT", f"{path}/versions/1/side", {"side": wrong}).status_code == 422
        assert _draw(admin, project, file, side=wrong).status_code == 422
    assert admin.send("PUT", f"{path}/versions/9/side", {"side": 1}).status_code == 404
    guest = invite("guest")
    member = {"username": "guest", "role": "viewer"}
    admin.send("PUT", f"/projects/{project['id']}/members", member)
    assert guest.send("PUT", f"{path}/versions/1/side", {"side": 2}).status_code == 403


def test_someone_chooses_what_stands_for_a_project(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """An object, a plate or a photo. Otherwise the first object that has a picture."""
    project = new_project(admin)
    path = f"/projects/{project['id']}"
    names = ("arm.stl", "board.stl", "later.stl")
    arm, board, later = (add_version(admin, project, name).json() for name in names)
    sliced = add_version(admin, project, "plate.gcode.3mf", _bambu()).json()
    _read(admin, project, 3)
    for file in (arm, board):
        assert _draw(admin, project, file).status_code == 200
    photos = [
        admin.send("POST", f"{path}/photos", {"upload_id": upload(admin, project, picture())})
        for _ in range(2)
    ]
    first, second = (photo.json()["id"] for photo in photos)

    def choose(item_id: str | None, browser: Browser = admin) -> int:
        answer = browser.send("PUT", f"{path}/cover", {"item_id": item_id})
        if answer.status_code == 200:
            assert answer.json()["cover"] == item_id
        return answer.status_code

    def standing() -> tuple[str | None, int | None, str]:
        (listed,) = admin.send("GET", "/projects").json()
        found = admin.http.get("/api/v1/search", params={"q": "lamp"}).json()[0]
        assert (found["object"], found["cover"]) == (listed["object"], listed["cover"])
        shown = listed["object"] or {"file_id": None, "plate": None}
        return shown["file_id"], shown["plate"], listed["cover"]

    assert reload(admin, project)["cover"] is None
    assert standing() == (arm["id"], None, first)
    assert choose(board["id"]) == 200
    assert standing() == (board["id"], None, first)
    assert choose(sliced["id"]) == 200
    assert standing() == (sliced["id"], 1, first), "a plate, although there are objects"
    assert choose(second) == 200
    assert standing() == (None, None, second)
    assert choose(later["id"]) == 200
    assert standing() == (arm["id"], None, first), "nobody looked at it yet"
    _draw(admin, project, later)
    assert standing() == (later["id"], None, first)

    # In the trash, it leaves its place. It takes it again when it comes back.
    admin.send("DELETE", f"{path}/files/{later['id']}")
    assert standing() == (arm["id"], None, first)
    assert reload(admin, project)["cover"] is None
    (entry,) = admin.send("GET", "/trash").json()
    assert admin.send("POST", f"/trash/{entry['id']}/restore").status_code == 200
    assert reload(admin, project)["cover"] == later["id"]
    assert choose(None) == 200
    assert standing() == (arm["id"], None, first)

    other = add_version(admin, new_project(admin, "Vase"), "vase.stl").json()
    assert choose(other["id"]) == 404
    guest = invite("guest")
    admin.send("PUT", f"{path}/members", {"username": "guest", "role": "viewer"})
    assert choose(board["id"], guest) == 403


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


def _two_plates(
    browser: Browser, now: bytes, before: bytes, name: str
) -> tuple[dict[str, Any], str]:
    """A project with two versions of a file, and where to ask what changed."""
    project = new_project(browser)
    for content in (before, now):
        file = add_version(browser, project, name, content).json()
    return project, f"/projects/{project['id']}/files/{file['id']}/versions/2/settings"


def test_what_changes_between_two_versions_is_read_when_asked(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """All the settings, for whoever sees the project, and for nobody else."""
    before, now = (
        (FIXTURES / f"bambu-studio-2.9.2{end}.gcode.3mf").read_bytes() for end in ("", "-changed")
    )
    project, path = _two_plates(admin, now, before, "plate.gcode.3mf")
    viewer, stranger = invite("viewer", "viewer"), invite("stranger")
    member = {"username": "viewer", "role": "viewer"}
    assert admin.send("PUT", f"/projects/{project['id']}/members", member).status_code == 200
    answer = viewer.send("GET", f"{path}?since=1")
    assert answer.status_code == 200, answer.text
    found = answer.json()
    assert (found["comparable"], found["more"]) == (True, 0)
    assert [(one["subject"], one["before"], one["after"]) for one in found["changes"]] == [
        ("supports", "0", "1"),
        ("nozzle", "220", "213"),
        ("infill", "15%", "37%"),
        ("walls", "2", "4"),
    ]
    assert "Jane" not in answer.text
    assert stranger.send("GET", f"{path}?since=1").status_code == 404
    assert admin.send("GET", f"{path}?since=3").status_code == 404
    assert admin.send("GET", f"{path}?since=0").status_code == 422
    version = _read(admin, project)
    assert version["details"]["slicing"]["changed"] == ["infill", "nozzle", "supports", "walls"]
    assert _read_in_the_library(project)["slicing"] == version["details"]["slicing"]


@pytest.mark.parametrize(
    ("name", "content"),
    [("arm.stl", CUBE), ("plate.gcode.3mf", BROKEN), ("cura.gcode", b";Layer height: 0.1\n")],
)
def test_files_without_known_settings_are_not_compared(
    admin: Browser, name: str, content: bytes
) -> None:
    """Nothing is said to be the same when nobody could look."""
    _, path = _two_plates(admin, content, content + b"\n", name)
    answer = admin.send("GET", f"{path}?since=1")
    assert answer.json() == {"comparable": False, "partial": False, "changes": [], "more": 0}


def test_a_ufp_of_cura_has_a_picture_and_settings(admin: Browser) -> None:
    """What it says of its settings is compared with those of the next version."""
    before = (FIXTURES / "cura-5.14.1.ufp").read_bytes()
    now = (FIXTURES / "cura-5.14.1-two-extruders.ufp").read_bytes()
    project, path = _two_plates(admin, now, before, "plate.ufp")
    version = _read(admin, project)
    assert version["analysis"] == "done"
    (plate,) = version["details"]["plates"]
    assert (plate["picture"], plate["grams"], plate["seconds"]) == (True, 5.89, 2121)
    picture_of = path.replace("/settings", "/picture?plate=1")
    assert admin.send_raw(picture_of).headers["Content-Type"] == "image/webp"
    found = admin.send("GET", f"{path}?since=1").json()
    assert (found["comparable"], found["partial"]) == (True, False)
    changed = {one["name"]: (one["before"], one["after"]) for one in found["changes"]}
    assert changed["infill_sparse_density"] == ("35", "30")


def test_two_gcodes_of_cura_only_say_what_was_changed(admin: Browser) -> None:
    """Whoever asks is told so: an empty value is that of the profile."""
    before = (FIXTURES / "cura-5.14.1-raft.gcode").read_bytes()
    now = (FIXTURES / "cura-5.14.1.gcode").read_bytes()
    _, path = _two_plates(admin, now, before, "plate.gcode")
    found = admin.send("GET", f"{path}?since=1").json()
    assert (found["comparable"], found["partial"]) == (True, True)
    changed = {one["name"]: (one["before"], one["after"]) for one in found["changes"]}
    assert changed["infill_sparse_density"] == ("", "35")
    assert changed["magic_fuzzy_skin_enabled"] == ("True", "")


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


# Files made to fill the disk


def _many_plates(count: int) -> bytes:
    drawn = picture((8, 8), "PNG")
    return archive(**{f"Metadata/plate_{number}.png": drawn for number in range(1, count + 1)})


def test_a_file_does_not_bring_pictures_without_end(admin: Browser) -> None:
    """Each one takes far more room once it is drawn again."""
    project = new_project(admin)
    add_version(admin, project, "man.3mf", _many_plates(130))
    version = _read(admin, project)
    drawn = [plate["number"] for plate in version["details"]["plates"] if plate["picture"]]
    assert drawn == list(range(1, 101))
    with open_database() as db:
        (one,) = db.scalars(select(FileVersion.id))
    assert len(list(pictures.folder(one).glob("plate_*"))) == 100


def test_the_pictures_of_a_file_have_a_size_together(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The last ones are left out, and the file still says the rest."""
    monkeypatch.setattr(analysis, "_MOST_DRAWN", 200)
    project = new_project(admin)
    add_version(admin, project, "man.3mf", _many_plates(20))
    plates = _read(admin, project)["details"]["plates"]
    assert plates[0]["picture"]
    assert not plates[-1]["picture"]
    assert len(plates) == 20
