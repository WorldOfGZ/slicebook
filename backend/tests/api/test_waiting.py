"""Files that arrive before anyone says which project they are for (docs/adr/0034)."""

import errno
import sqlite3
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from conftest import PASSWORD, Browser
from library import (
    CUBE,
    TALLER,
    add_version,
    folder,
    new_project,
    picture,
    reload,
    send_piece,
    sha256,
)
from sqlalchemy import select, update

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models import Analysis, Upload, User, WaitingFile
from slicebook.services import analysis, waiting
from slicebook.storage import disk, library, pictures

_SLICED = Path(__file__).parents[1] / "fixtures" / "orcaslicer-2.5.4.gcode.3mf"
_DRAWING = "x=10&y=20&z=30&volume=6000&scale=0.1&color=%23ff8800"


def _shelf() -> Path:
    return get_settings().library_dir / "_waiting"


def _left() -> list[str]:
    return sorted(path.name for path in _shelf().iterdir())


def _upload(browser: Browser, content: bytes) -> str:
    answer = browser.send("POST", "/waiting/uploads", {"size": len(content)})
    assert answer.status_code == 201, answer.text
    path = f"/waiting/uploads/{answer.json()['id']}"
    half = len(content) // 2
    assert send_piece(browser, path, 0, content[:half]).status_code == 200
    assert browser.send("GET", path).json()["received"] == half
    assert send_piece(browser, path, half, content[half:]).status_code == 200
    return answer.json()["id"]


def _drop(browser: Browser, name: str = "bracket.stl", content: bytes = CUBE) -> dict[str, Any]:
    answer = browser.send(
        "POST", "/waiting", {"upload_id": _upload(browser, content), "name": name}
    )
    assert answer.status_code == 201, answer.text
    return answer.json()


def _sort(browser: Browser, file: dict[str, Any], **where: object) -> dict[str, Any]:
    answer = browser.send("POST", f"/waiting/{file['id']}/sort", where)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _list(browser: Browser) -> list[dict[str, Any]]:
    return browser.send("GET", "/waiting").json()


def _where(file: dict[str, Any]) -> list[tuple[str, str | None, int | None]]:
    return [(place["project"], place["file"], place["number"]) for place in file["places"]]


def test_a_file_waits_before_there_is_any_project(admin: Browser) -> None:
    """It is in the library from the start: what people sent is safe, sorted or not."""
    file = _drop(admin, "boite-a-vis.stl")
    assert (_shelf() / "boite-a-vis.stl").read_bytes() == CUBE
    assert not list(get_settings().uploads_dir.iterdir())
    assert not list((get_settings().library_dir / ".incoming").iterdir())
    assert (file["title"], file["places"], file["known"]) == ("Boite a vis", [], None)
    assert _list(admin) == [file]
    answer = admin.send_raw(f"/waiting/{file['id']}/content")
    assert (answer.content, answer.headers["content-type"]) == (CUBE, "application/octet-stream")
    assert answer.headers["content-disposition"].startswith("attachment")
    # A first project is still possible.
    assert new_project(admin)["folder"] == "desk-lamp"


def test_a_file_becomes_a_version_of_the_file_that_its_name_leads_to(admin: Browser) -> None:
    """The usual case: the next version of something, with a name of its own."""
    project = new_project(admin, "Camera mount")
    add_version(admin, project, "arm.stl")
    file = _drop(admin, "Arm_v2 (1).stl", TALLER)
    assert _where(file) == [("Camera mount", "arm.stl", 2)]
    (place,) = file["places"]
    done = _sort(admin, file, project_id=place["project_id"], file_id=place["file_id"])
    assert done == place
    (kept,) = reload(admin, project)["files"]
    assert [one["number"] for one in kept["versions"]] == [1, 2]
    assert (kept["versions"][1]["sent_as"], kept["versions"][1]["sha256"]) == (
        "Arm_v2 (1).stl",
        sha256(TALLER),
    )
    assert (folder(project) / "arm.stl" / "v002_arm.stl").read_bytes() == TALLER
    assert _list(admin) == []
    assert _left() == []
    # The name of a version leads there too.
    add_version(admin, project, "support.stl", CUBE + b" ", file_id=kept["id"])
    assert _where(_drop(admin, "support-v4.stl", TALLER + b" ")) == [("Camera mount", "arm.stl", 4)]


def test_a_file_starts_a_project(admin: Browser) -> None:
    """With the title it proposes, or another one."""
    done = _sort(admin, _drop(admin, "boite-a-vis_v3.stl"))
    assert (done["project"], done["file"], done["number"]) == (
        "Boite a vis",
        "boite-a-vis_v3.stl",
        1,
    )
    named = _sort(admin, _drop(admin, "hook.stl", TALLER), title="Wall hook")
    assert named["project"] == "Wall hook"
    titles = [project["title"] for project in admin.send("GET", "/projects").json()]
    assert titles == ["Wall hook", "Boite a vis"]


@pytest.mark.parametrize(
    ("name", "places"),
    [
        # The project has the object: what is sliced from it goes there.
        ("arm_PLA_1h7m.gcode", [("Camera mount", None, None)]),
        # The title of a project.
        ("camera-mount.step", [("Camera mount", None, None)]),
        # Two projects have one: people choose.
        ("base.stl", [("Lamp", "base.stl", 2), ("Camera mount", "base.stl", 2)]),
        ("ARM_rev2.STL", [("Camera mount", "arm.stl", 2)]),
        ("arm-final (2).stl", [("Camera mount", "arm.stl", 2)]),
        ("armchair.stl", []),
        # Names that programs give, or that say nothing.
        ("part.stl", []),
        ("v2.stl", []),
        ("(1).stl", []),
        ("notes", []),
    ],
)
def test_only_the_obvious_is_proposed(
    admin: Browser, name: str, places: list[tuple[str, str | None, int | None]]
) -> None:
    """A wrong place is worse than none: "Sort everything" follows what is proposed."""
    camera = new_project(admin, "Camera mount")
    lamp = new_project(admin, "Lamp")
    for project, file in ((camera, "arm.stl"), (camera, "base.stl"), (camera, "part.stl")):
        assert add_version(admin, project, file).status_code == 201
    assert add_version(admin, lamp, "base.stl").status_code == 201
    content = {".gcode": b"G28\n", ".step": b"ISO-10303-21;"}.get(Path(name).suffix, TALLER)
    assert _where(_drop(admin, name, content)) == places


def test_a_file_that_is_there_already_says_where(admin: Browser) -> None:
    """The same content, whatever its name."""
    project = new_project(admin, "Wall hook")
    add_version(admin, project, "hook.stl")
    add_version(admin, project, "hook.stl", TALLER)
    file = _drop(admin, "download (3).stl", CUBE)
    known = file["known"]
    assert (known["project"], known["file"], known["number"]) == ("Wall hook", "hook.stl", 1)
    assert admin.send("DELETE", f"/waiting/{file['id']}").status_code == 204
    assert _list(admin) == []
    assert _left() == []
    assert admin.send("DELETE", f"/waiting/{file['id']}").status_code == 404


def test_the_same_file_sent_again_waits_once(admin: Browser) -> None:
    """Another content with the same name is another file."""
    first = _drop(admin)
    again = _drop(admin, "Bracket.STL")
    other = _drop(admin, content=TALLER)
    assert first["id"] != again["id"]
    assert [one["id"] for one in _list(admin)] == [other["id"], again["id"]]
    assert len(_left()) == 2


def test_asking_twice_does_it_once(admin: Browser) -> None:
    """The answer can be lost while a large file is copied to a slow share."""
    body = {"upload_id": _upload(admin, CUBE), "name": "hook.stl"}
    first, second = (admin.send("POST", "/waiting", body).json() for _ in range(2))
    assert first == second
    done = [_sort(admin, first, title="Hook") for _ in range(2)]
    assert done[0] == done[1]
    (project,) = admin.send("GET", "/projects").json()
    assert (project["title"], project["files"]) == ("Hook", 1)


def test_two_windows_that_sort_the_same_file(admin: Browser) -> None:
    """One of them does it, and both learn where it went."""
    file = _drop(admin, "hook.stl")
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(lambda _: _sort(admin, file), range(4)))
    assert all(one == done[0] for one in done)
    assert len(admin.send("GET", "/projects").json()) == 1


def test_nobody_else_sees_what_waits(admin: Browser, invite: Callable[..., Browser]) -> None:
    """Not even an administrator: it is not shared until it is in a project."""
    guest = invite("guest")
    file = _drop(guest)
    assert _list(admin) == []
    path = f"/waiting/{file['id']}"
    refused = [
        admin.send("POST", f"{path}/sort", {}),
        admin.send("DELETE", path),
        admin.send_raw(f"{path}/content"),
        admin.send_raw(f"{path}/picture"),
        admin.http.put(f"/api/v1{path}/picture?{_DRAWING}", content=picture(kind="PNG")),
        admin.send("GET", f"/waiting/uploads/{file['id']}"),
    ]
    assert [answer.status_code for answer in refused] == [404] * 6
    # Nor does its owner learn anything of the projects of others.
    other = new_project(admin, "Secret")
    add_version(admin, other, "bracket.stl")
    (seen,) = _list(guest)
    assert (seen["known"], seen["places"]) == (None, [])
    denied = guest.send("POST", f"{path}/sort", {"project_id": other["id"]})
    assert denied.status_code == 404


def test_a_project_that_one_may_only_view_gets_nothing(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """It is not proposed either, although its content is known."""
    guest = invite("guest")
    project = new_project(admin, "Shared")
    add_version(admin, project, "bracket.stl")
    member = {"username": "guest", "role": "viewer"}
    assert admin.send("PUT", f"/projects/{project['id']}/members", member).status_code == 200
    file = _drop(guest)
    assert (file["places"], file["known"]["project"]) == ([], "Shared")
    where = {"project_id": project["id"]}
    assert guest.send("POST", f"/waiting/{file['id']}/sort", where).status_code == 403
    admin.send("PUT", f"/projects/{project['id']}/members", {**member, "role": "editor"})
    assert _where(_list(guest)[0]) == [("Shared", "bracket.stl", 2)]
    assert _sort(guest, file, **where)["number"] == 2


def test_an_account_that_only_views_cannot_send(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """One that has just become one keeps what it sent, and can only take it away."""
    viewer = invite("viewer", "viewer")
    assert viewer.send("POST", "/waiting/uploads", {"size": 3}).status_code == 403
    assert _list(viewer) == []
    guest = invite("guest")
    file, ready = _drop(guest), _upload(guest, TALLER)
    (account,) = (one for one in admin.send("GET", "/users").json() if one["username"] == "guest")
    admin.send("PATCH", f"/users/{account['id']}", {"role": "viewer"})
    body = {"upload_id": ready, "name": "tall.stl"}
    assert guest.send("POST", "/waiting", body).status_code == 403
    assert [one["places"] for one in _list(guest)] == [[]]
    assert guest.send("POST", f"/waiting/{file['id']}/sort", {}).status_code == 403
    assert guest.send("DELETE", f"/waiting/{file['id']}").status_code == 204


def test_the_files_of_an_account_go_with_it(admin: Browser, invite: Callable[..., Browser]) -> None:
    """Nobody else could see them, nor delete them."""
    guest = invite("guest")
    mine, theirs = _drop(admin, "mine.stl"), _drop(guest, "theirs.stl")
    pictures.prepare(uuid.UUID(theirs["id"]))
    (account,) = (one for one in admin.send("GET", "/users").json() if one["username"] == "guest")
    admin.send("POST", "/me/confirm", {"password": PASSWORD})
    assert admin.send("DELETE", f"/users/{account['id']}").status_code == 204
    assert _left() == ["mine.stl"]
    assert [one["id"] for one in _list(admin)] == [mine["id"]]
    assert not pictures.folder(uuid.UUID(theirs["id"])).exists()


def test_what_waits_is_in_what_someone_downloads_about_themselves(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Nobody else could tell them."""
    guest = invite("guest")
    _drop(guest, "mine.stl")
    [found] = guest.send("GET", "/me/export").json()["waiting"]
    assert (found["name"], found["size"]) == ("mine.stl", len(CUBE))
    assert admin.send("GET", "/me/export").json()["waiting"] == []


def test_a_token_for_one_project_does_not_reach_what_waits(admin: Browser) -> None:
    """It was made for that project, and nothing else."""
    project = new_project(admin)
    admin.send("POST", "/me/confirm", {"password": PASSWORD})
    body = {"name": "ci", "scope": "write", "project_id": project["id"]}
    secret = admin.send("POST", "/me/tokens", body).json()["secret"]
    answer = admin.send_raw("/waiting", {"Authorization": f"Bearer {secret}"})
    assert answer.status_code == 403


@pytest.mark.parametrize(
    "where",
    [
        {"file_id": str(uuid.uuid7())},
        {"project_id": str(uuid.uuid7()), "title": "Both"},
        {"title": " "},
    ],
)
def test_a_place_that_makes_no_sense_is_refused(admin: Browser, where: dict[str, str]) -> None:
    """Before anything moves."""
    file = _drop(admin)
    assert admin.send("POST", f"/waiting/{file['id']}/sort", where).status_code == 422
    assert _left() == ["bracket.stl"]


def test_what_cannot_be_sorted_still_waits(admin: Browser) -> None:
    """An unknown project, a file with another extension, a content that changed on the disk."""
    project = new_project(admin)
    step = add_version(admin, project, "arm.step", b"ISO-10303-21;").json()
    file = _drop(admin)
    unknown = admin.send("POST", f"/waiting/{file['id']}/sort", {"project_id": str(uuid.uuid7())})
    wrong = admin.send(
        "POST",
        f"/waiting/{file['id']}/sort",
        {"project_id": project["id"], "file_id": step["id"]},
    )
    assert (unknown.status_code, wrong.json()["code"]) == (404, "wrong_extension")
    (_shelf() / "bracket.stl").write_bytes(TALLER)
    damaged = admin.send("POST", f"/waiting/{file['id']}/sort", {})
    assert (damaged.status_code, damaged.json()["code"]) == (409, "file_damaged")
    (_shelf() / "bracket.stl").unlink()
    missing = admin.send("POST", f"/waiting/{file['id']}/sort", {})
    assert (missing.status_code, missing.json()["code"]) == (404, "file_missing")
    assert len(_list(admin)) == 1
    # No project was made on the way, and the line can go although the file is not there.
    assert len(admin.send("GET", "/projects").json()) == 1
    assert admin.send("DELETE", f"/waiting/{file['id']}").status_code == 204


def test_the_content_must_match_the_extension(admin: Browser) -> None:
    """Said when the file is sent, and not when it is sorted."""
    body = {"upload_id": _upload(admin, b"<html>nothing</html>"), "name": "part.stl"}
    answer = admin.send("POST", "/waiting", body)
    assert (answer.status_code, answer.json()["code"]) == (422, "wrong_content")
    assert _list(admin) == []


def test_an_upload_of_a_project_does_not_wait(admin: Browser) -> None:
    """Nor the other way round: each upload has its own way."""
    project = new_project(admin)
    ready = _upload(admin, CUBE)
    body = {"upload_id": ready, "name": "bracket.stl"}
    assert admin.send("POST", f"/projects/{project['id']}/files", body).status_code == 404
    assert admin.send("DELETE", f"/waiting/uploads/{ready}").status_code == 204
    assert admin.send("POST", "/waiting", body).status_code == 404
    with open_database() as db:
        assert not db.scalars(select(Upload)).all()


def test_a_library_that_is_away_takes_nothing(admin: Browser) -> None:
    """Files would be hidden once the share comes back."""
    file = _drop(admin)
    ready = _upload(admin, TALLER)
    root = get_settings().library_dir
    away = root.with_name("away")
    root.rename(away)
    root.mkdir()
    body = {"upload_id": ready, "name": "tall.stl"}
    answers = [
        admin.send("POST", "/waiting", body),
        admin.send("DELETE", f"/waiting/{file['id']}"),
    ]
    assert [answer.json()["code"] for answer in answers] == ["library_unavailable"] * 2
    assert not list(root.iterdir())
    root.rmdir()
    away.rename(root)
    assert [one["id"] for one in _list(admin)] == [file["id"]]
    assert admin.send("POST", "/waiting", body).status_code == 201


def test_a_file_that_could_not_be_deleted_is_sorted_all_the_same(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is in its project. What is left is only a file too many."""
    file, twin = _drop(admin), _drop(admin, "twin.stl", TALLER)

    def refuse(*_parts: str) -> None:
        with disk.reported():
            raise OSError(errno.EACCES, "refused")

    monkeypatch.setattr(library, "delete", refuse)
    assert _sort(admin, file)["number"] == 1
    assert _drop(admin, "twin.stl", TALLER)["id"] != twin["id"]
    assert len(_list(admin)) == 1


def test_the_picture_follows_the_file(admin: Browser) -> None:
    """The browser draws it once: neither the server nor the next page has to."""
    file = _drop(admin)
    path = f"/waiting/{file['id']}/picture"
    assert file["picture"] is None
    assert admin.send_raw(path).status_code == 404
    drawn = admin.http.put(f"/api/v1{path}?{_DRAWING}", content=picture(kind="PNG"))
    assert drawn.status_code == 200, drawn.text
    assert drawn.json()["picture"]["color"] == "#ff8800"
    shown = admin.send_raw(path)
    assert (shown.status_code, shown.headers["content-type"]) == (200, "image/webp")
    done = _sort(admin, file, title="Bracket")
    project = admin.send("GET", f"/projects/{done['project_id']}").json()
    (version,) = project["files"][0]["versions"]
    assert version["picture"] == drawn.json()["picture"]
    assert version["shape"] == {"x": 10, "y": 20, "z": 30, "volume": 6000}
    kept = f"/projects/{done['project_id']}/files/{done['file_id']}/versions/1/picture"
    assert admin.send_raw(kept).content == shown.content


def _wait_until_read(browser: Browser) -> dict[str, Any]:
    with open_database() as db:
        while analysis.read_next(db):
            pass
    return _list(browser)[0]


def test_what_a_sliced_file_says_is_read_while_it_waits(admin: Browser) -> None:
    """Its first plate stands for it, and the project gets all of it."""
    _drop(admin, "lamp.gcode.3mf", _SLICED.read_bytes())
    file = _wait_until_read(admin)
    assert (file["analysis"], file["plate"]) == ("done", 1)
    assert admin.send_raw(f"/waiting/{file['id']}/picture?plate=1").status_code == 200
    done = _sort(admin, file)
    project = admin.send("GET", f"/projects/{done['project_id']}").json()
    (version,) = project["files"][0]["versions"]
    assert (version["analysis"], len(version["details"]["plates"]) > 0) == ("done", True)


def test_a_file_that_says_nothing_or_is_gone(admin: Browser) -> None:
    """Neither stops the ones that follow."""
    _drop(admin, "broken.gcode.3mf", _SLICED.read_bytes()[-2000:])
    assert _wait_until_read(admin)["analysis"] == "failed"


def test_a_file_taken_away_while_it_is_read_leaves_nothing(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reading takes a while. One that got a project meanwhile is read there."""
    monkeypatch.setattr(analysis, "wake", lambda: None)
    file = _drop(admin, "lamp.gcode.3mf", _SLICED.read_bytes())
    waiting_id = uuid.UUID(file["id"])
    read = analysis._read

    def remove_then_read(*about: Any) -> Any:
        found = read(*about)
        with open_database() as other:
            row = other.get_one(WaitingFile, waiting_id)
            library.delete(library.WAITING, row.filename)
            other.delete(row)
            other.commit()
        return found

    monkeypatch.setattr(analysis, "_read", remove_then_read)
    with open_database() as db:
        db.execute(update(WaitingFile).values(analysis=Analysis.PENDING))
        db.commit()
        assert analysis.read_next(db)
    assert not pictures.folder(waiting_id).exists()


def test_names_keep_their_capitals_in_a_title() -> None:
    """What was added goes, what was written stays."""
    titles = {
        "MK4S_fan-duct_v12.stl": "MK4S fan duct",
        "etagere.3mf": "Etagere",
        "arm_PLA_1h7m.gcode": "Arm",
        "v2.stl": "V2",
        "(1).stl": "(1)",
    }
    assert {name: waiting._title(name) for name in titles} == titles


# The name of a file on the disk, that two people may want


def test_a_name_that_someone_else_got_meanwhile_is_left_alone(
    admin: Browser, invite: Callable[..., Browser], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same file is sent again while it is being sorted, and its name is free for a moment."""
    guest = invite("guest")
    file = _drop(admin)
    join = waiting.files.join

    def meanwhile(*all_: Any) -> Any:
        _drop(admin)
        _drop(guest, content=TALLER)
        return join(*all_)

    with open_database() as db:
        owner = db.scalars(select(User).where(User.username == "owner")).one()
        with monkeypatch.context() as patched:
            patched.setattr(waiting.files, "join", meanwhile)
            waiting.sort(db, owner, uuid.UUID(file["id"]), title="Bracket")
    (theirs,) = _list(guest)
    answer = guest.send_raw(f"/waiting/{theirs['id']}/content")
    assert (answer.status_code, answer.content) == (200, TALLER)
    assert _left() == ["bracket-2.stl", "bracket.stl"]


def test_a_line_without_its_file_does_not_give_the_one_of_someone_else(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Its file was deleted, and the line is still there for a moment, or for good."""
    guest = invite("guest")
    file = _drop(admin)
    (_shelf() / "bracket.stl").unlink()
    theirs = _drop(guest, content=TALLER)
    assert _left() == ["bracket-2.stl"]
    answer = admin.send("GET", f"/waiting/{file['id']}/content")
    assert (answer.status_code, answer.json()["code"]) == (404, "file_missing")
    assert guest.send_raw(f"/waiting/{theirs['id']}/content").content == TALLER
    # Put there by hand: it is not the file that was sent.
    (_shelf() / "bracket.stl").write_bytes(TALLER)
    answer = admin.send("GET", f"/waiting/{file['id']}/content")
    assert (answer.status_code, answer.json()["code"]) == (409, "file_damaged")


def test_a_file_that_nobody_would_own_does_not_stay(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The database refuses its line, once the file is in its place."""

    def refuse(*_all: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    upload = _upload(admin, CUBE)
    with monkeypatch.context() as patched:
        patched.setattr(waiting, "_write_down", refuse)
        body = {"upload_id": upload, "name": "bracket.stl"}
        assert admin.send("POST", "/waiting", body).status_code == 500
    assert (_left(), _list(admin)) == ([], [])
    # The upload is still there.
    assert admin.send("POST", "/waiting", body).status_code == 201
    assert _left() == ["bracket.stl"]
