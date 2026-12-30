"""Sending files, and what becomes of them in the library."""

import errno
import shutil
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
import structlog
from conftest import Browser
from library import (
    CUBE,
    TALLER,
    add_version,
    denied,
    folder,
    manifest,
    new_project,
    picture,
    refused,
    reload,
    send_piece,
    sha256,
    upload,
)

from slicebook.core import http
from slicebook.core.config import get_settings
from slicebook.storage import library


def _path(project: dict[str, Any], file: dict[str, Any], rest: str = "") -> str:
    return f"/projects/{project['id']}/files/{file['id']}{rest}"


def test_a_version_is_in_the_library_with_its_name_and_its_hash(admin: Browser) -> None:
    """What the library is for: the file is there, whole, whatever happens to the application."""
    project = new_project(admin)
    answer = add_version(admin, project, comment="First try")
    assert answer.status_code == 201, answer.text
    file = answer.json()
    (version,) = file["versions"]
    assert (file["name"], file["role"]) == ("bracket.stl", "mesh")
    assert (version["number"], version["size"]) == (1, len(CUBE))
    assert (version["comment"], version["author"]) == ("First try", "owner")

    stored = folder(project) / "bracket.stl" / "v001_bracket.stl"
    assert stored.read_bytes() == CUBE
    assert version["sha256"] == sha256(CUBE)
    assert manifest(project)["files"][0]["versions"][0] == {
        "number": 1,
        "file": "v001_bracket.stl",
        "sent_as": None,
        "side": 0,
        "size": len(CUBE),
        "sha256": sha256(CUBE),
        "comment": "First try",
        "sources": [],
        "details": None,
        "created_at": version["created_at"][:19] + "+00:00",
    }
    assert not list(get_settings().uploads_dir.iterdir())
    assert not list((get_settings().library_dir / ".incoming").iterdir())


def test_the_same_name_adds_a_version(admin: Browser) -> None:
    """Whatever the case: they would be one file on a Windows share."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    again = add_version(admin, project, "Bracket.STL", TALLER).json()
    assert again["id"] == file["id"]
    assert [version["number"] for version in again["versions"]] == [1, 2]
    names = sorted(path.name for path in (folder(project) / "bracket.stl").iterdir())
    assert names == ["v001_bracket.stl", "v002_bracket.stl"]


def test_a_content_that_is_there_already_is_told_before_it_is_added(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Only told: nobody is kept from having it twice, nor learns what they cannot see."""

    def copy(browser: Browser, project: dict[str, Any], content: bytes) -> dict[str, Any] | None:
        base = f"/projects/{project['id']}/uploads"
        answer = browser.send("GET", f"{base}/{upload(browser, project, content)}/copy")
        assert answer.status_code == 200, answer.text
        return answer.json()

    lamp, hook = new_project(admin), new_project(admin, "Wall hook")
    assert copy(admin, lamp, CUBE) is None
    first = add_version(admin, hook, "hook.stl").json()
    assert copy(admin, lamp, CUBE) == {
        "project_id": hook["id"],
        "project": "Wall hook",
        "file_id": first["id"],
        "file": "hook.stl",
        "number": 1,
        "mine": True,
    }
    # As long, and still something else.
    assert copy(admin, lamp, CUBE.replace(b"cube", b"tube")) is None
    # The one of the same project says more.
    assert add_version(admin, lamp).status_code == 201
    for project, title in ((lamp, "Desk lamp"), (hook, "Wall hook")):
        found = copy(admin, project, CUBE)
        assert found is not None
        assert found["project"] == title

    guest = invite("guest")
    assert copy(guest, new_project(guest, "Mine"), CUBE) is None
    half = guest.send("GET", f"/projects/{lamp['id']}/uploads/{uuid.uuid7()}/copy")
    assert half.status_code == 404


def test_a_copy_is_only_looked_for_once_all_of_it_is_here(admin: Browser) -> None:
    """Half a file is no copy of anything."""
    project = new_project(admin)
    base = f"/projects/{project['id']}/uploads"
    begun = admin.send("POST", base, {"size": len(CUBE)}).json()
    assert admin.send("GET", f"{base}/{begun['id']}/copy").status_code == 422


def test_a_version_of_a_chosen_file_may_have_another_name(admin: Browser) -> None:
    """Slicers and CAD programs add their own words to names."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    sent = add_version(admin, project, "bracket final.stl", TALLER, file_id=file["id"]).json()
    assert (sent["id"], sent["name"], len(sent["versions"])) == (file["id"], "bracket.stl", 2)
    # The name it had is not lost: it is shown, searched, and follows a restoration.
    assert [version["sent_as"] for version in sent["versions"]] == [None, "bracket final.stl"]
    restored = admin.send("POST", f"{_path(project, file)}/versions/2/restore").json()
    assert restored["versions"][-1]["sent_as"] == "bracket final.stl"
    (hit,) = admin.send("GET", "/search?q=final").json()
    assert (hit["title"], hit["excerpt"]) == ("bracket.stl", "bracket final.stl bracket final.stl")
    wrong = add_version(admin, project, "bracket.gcode", b"G28\n", file_id=file["id"])
    assert (wrong.status_code, wrong.json()["code"]) == (409, "wrong_extension")
    unknown = add_version(admin, project, file_id=str(uuid.uuid7()))
    assert unknown.status_code == 404


def test_the_content_must_match_the_extension(admin: Browser) -> None:
    """A page renamed to .stl, or a file that was cut short."""
    project = new_project(admin)
    answer = add_version(admin, project, "part.stl", b"<html>nothing to print</html>")
    assert (answer.status_code, answer.json()["code"]) == (422, "wrong_content")
    assert reload(admin, project)["files"] == []


def test_pieces_arrive_in_order(admin: Browser) -> None:
    """A piece sent twice, or too early, changes nothing: the answer says where to go on."""
    project = new_project(admin)
    base = f"/projects/{project['id']}/uploads"
    state = admin.send("POST", base, {"size": 10}).json()
    assert state["received"] == 0
    path = f"{base}/{state['id']}"
    assert send_piece(admin, path, 0, b"01234").json()["received"] == 5
    assert send_piece(admin, path, 0, b"01234").json()["received"] == 5
    assert send_piece(admin, path, 8, b"89").json()["received"] == 5
    assert admin.send("GET", path).json()["received"] == 5
    early = {"upload_id": state["id"], "name": "notes.txt"}
    assert admin.send("POST", f"/projects/{project['id']}/files", early).status_code == 422
    assert send_piece(admin, path, 5, b"567890").status_code == 422
    assert send_piece(admin, path, 5, b"56789").json()["received"] == 10
    file = admin.send("POST", f"/projects/{project['id']}/files", early).json()
    assert (file["role"], file["versions"][0]["size"]) == ("other", 10)


def test_asking_twice_adds_the_version_once(admin: Browser) -> None:
    """The answer can be lost while a large file is copied to a slow share."""
    project = new_project(admin)
    body = {"upload_id": upload(admin, project, CUBE), "name": "bracket.stl"}
    path = f"/projects/{project['id']}/files"
    first, second = admin.send("POST", path, body), admin.send("POST", path, body)
    assert first.json() == second.json()
    elsewhere = new_project(admin, "Other")
    answer = admin.send("POST", f"/projects/{elsewhere['id']}/files", body)
    assert answer.status_code == 404


def test_versions_sent_together_get_their_own_numbers(admin: Browser) -> None:
    """Two people, or two windows."""
    project = new_project(admin)
    uploads = [upload(admin, project, CUBE + bytes([48 + count])) for count in range(6)]
    path = f"/projects/{project['id']}/files"

    def send(upload_id: str) -> int:
        body = {"upload_id": upload_id, "name": "bracket.stl"}
        return admin.send("POST", path, body).status_code

    with ThreadPoolExecutor(6) as threads:
        assert list(threads.map(send, uploads)) == [201] * 6
    (file,) = reload(admin, project)["files"]
    assert [version["number"] for version in file["versions"]] == [1, 2, 3, 4, 5, 6]
    for version in file["versions"]:
        stored = folder(project) / file["name"] / f"v{version['number']:03}_bracket.stl"
        assert sha256(stored.read_bytes()) == version["sha256"]


def test_an_upload_belongs_to_who_started_it(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Even when both may change the project."""
    project = new_project(admin)
    friend = invite("friend")
    member = {"username": "friend", "role": "editor"}
    admin.send("PUT", f"/projects/{project['id']}/members", member)
    path = f"/projects/{project['id']}/uploads/{upload(admin, project, CUBE)}"
    assert friend.send("GET", path).status_code == 404
    assert friend.send("DELETE", path).status_code == 404
    assert admin.send("DELETE", path).status_code == 204
    assert admin.send("GET", path).status_code == 404
    assert not list(get_settings().uploads_dir.iterdir())


def test_the_limit_is_the_one_of_the_settings(admin: Browser) -> None:
    """Refused when it is announced, not after an hour of sending."""
    project = new_project(admin)
    settings = admin.send("GET", "/settings").json()["settings"]
    assert settings["max_upload_mb"] == 500
    admin.send("PUT", "/settings", {**settings, "max_upload_mb": 1})
    path = f"/projects/{project['id']}/uploads"
    answer = admin.send("POST", path, {"size": 1024 * 1024 + 1})
    assert (answer.status_code, answer.json()["code"]) == (413, "too_large")
    assert admin.send("POST", path, {"size": 1024 * 1024}).status_code == 201
    assert admin.send("POST", path, {"size": 0}).status_code == 422


def test_no_request_fills_the_memory(admin: Browser) -> None:
    """The answer is the one of a proxy with a limit, so the sender cuts smaller pieces."""
    project = new_project(admin)
    size = 2 * http.MAX_PIECE
    state = admin.send("POST", f"/projects/{project['id']}/uploads", {"size": size}).json()
    path = f"/projects/{project['id']}/uploads/{state['id']}"
    assert send_piece(admin, path, 0, b"0" * (http.MAX_PIECE + 1)).status_code == 413
    sent = send_piece(admin, path, 0, b"0" * http.MAX_PIECE)
    assert sent.json()["received"] == http.MAX_PIECE
    # Everything else is far smaller, and a stranger can try it too.
    huge = b'{"title": "' + b"0" * http.MAX_BODY + b'"}'
    headers = {"Content-Type": "application/json"}
    assert admin.http.post("/api/v1/session", content=huge, headers=headers).status_code == 413


def test_downloading_gives_the_file_back(admin: Browser) -> None:
    """As it was sent, and never opened as a page of this site."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    answer = admin.send_raw(_path(project, file, "/versions/1/content"))
    assert answer.content == CUBE
    assert answer.headers["Content-Disposition"] == 'attachment; filename="v001_bracket.stl"'
    assert answer.headers["Content-Type"] == "application/octet-stream"
    assert answer.headers["Cache-Control"] == "no-store"
    assert admin.send("GET", _path(project, file, "/versions/2/content")).status_code == 404


def test_a_file_that_is_missing_and_one_that_is_refused(admin: Browser) -> None:
    """Both are told apart, also in the logs: only one of them has to be found again."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    path = _path(project, file, "/versions/1/content")
    with refused("v001_bracket.stl"), structlog.testing.capture_logs() as logs:
        answer = admin.send("GET", path)
    assert (answer.status_code, answer.json()["code"]) == (503, "library_unavailable")
    assert [one["error"] for one in logs if one["event"] == "the disk failed"] == ["EACCES"]
    assert admin.send_raw(path).content == CUBE

    (folder(project) / "bracket.stl" / "v001_bracket.stl").unlink()
    with structlog.testing.capture_logs() as logs:
        gone = admin.send("GET", path)
    assert (gone.status_code, gone.json()["code"]) == (404, "file_missing")
    told = [one["event"] for one in logs if one["log_level"] == "warning"]
    assert told == ["a file is missing from the library"]
    assert "bracket" not in str(logs)


def test_a_share_that_denies_a_file_is_asked_again(admin: Browser) -> None:
    """Nobody is told that a file is gone while it is in its folder."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    path = _path(project, file, "/versions/1/content")
    with denied("v001_bracket.stl"), structlog.testing.capture_logs() as logs:
        assert admin.send_raw(path).content == CUBE
    told = [one["event"] for one in logs if one["log_level"] == "warning"]
    assert told == ["the library denied a file that is there"]

    with denied("v001_bracket.stl", for_good=True), structlog.testing.capture_logs() as logs:
        answer = admin.send("GET", path)
    assert (answer.status_code, answer.json()["code"]) == (503, "library_unavailable")
    # Windows has another name for it.
    stale = errno.errorcode[errno.ESTALE]
    assert [one["error"] for one in logs if one["event"] == "the disk failed"] == [stale]
    assert "bracket" not in str(logs)

    # Its folder is gone too, then the whole library: only this last one can come back by itself.
    shutil.rmtree(folder(project) / "bracket.stl")
    assert admin.send("GET", path).json()["code"] == "file_missing"
    for left in get_settings().library_dir.iterdir():
        shutil.rmtree(left)
    assert admin.send("GET", path).json()["code"] == "library_unavailable"


def test_restoring_adds_a_version(admin: Browser) -> None:
    """History is never rewritten."""
    project = new_project(admin)
    file = add_version(admin, project, comment="Good one").json()
    add_version(admin, project, content=TALLER)
    restored = admin.send("POST", _path(project, file, "/versions/1/restore")).json()
    assert [version["sha256"] for version in restored["versions"]] == [
        sha256(CUBE),
        sha256(TALLER),
        sha256(CUBE),
    ]
    assert restored["versions"][-1]["comment"] == "Good one"

    (folder(project) / "bracket.stl" / "v002_bracket.stl").write_bytes(b"damaged")
    answer = admin.send("POST", _path(project, file, "/versions/2/restore"))
    assert (answer.status_code, answer.json()["code"]) == (409, "file_damaged")


def test_the_good_version_is_not_always_the_last(admin: Browser) -> None:
    """A newer one may be a trial. The good one is chosen, and stays when others are sent."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    add_version(admin, project, content=TALLER)
    for number in (1, 2):
        drawn = admin.http.put(
            f"/api/v1{_path(project, file, f'/versions/{number}/picture')}",
            params={"x": 1, "y": 1, "z": 1, "volume": 1, "scale": 1, "color": "#f0b010"},
            content=picture((640, 480), "PNG"),
            headers={"Content-Type": "application/octet-stream"},
        )
        assert drawn.json()["good"] is None

    def shown() -> tuple[int, int, int | None]:
        """What the list of projects shows, by its number and by its picture, and the library."""
        (card,) = admin.send("GET", "/projects").json()
        return card["version"], card["object"]["number"], manifest(project)["files"][0]["good"]

    assert shown() == (2, 2, None)
    good = _path(project, file, "/good")
    assert admin.send("PUT", good, {"number": 1}).json()["good"] == 1
    assert shown() == (1, 1, 1)
    assert add_version(admin, project).json()["good"] == 1
    assert shown() == (1, 1, 1)

    # In the trash, it leaves its place to the last one, and takes it again if it comes back.
    assert admin.send("DELETE", _path(project, file, "/versions/1")).status_code == 204
    assert reload(admin, project)["files"][0]["good"] is None
    assert shown() == (3, 2, None)
    (entry,) = admin.send("GET", "/trash").json()
    assert admin.send("POST", f"/trash/{entry['id']}/restore").is_success
    assert reload(admin, project)["files"][0]["good"] == 1

    unknown = admin.send("PUT", good, {"number": 9})
    assert (unknown.status_code, unknown.json()["code"]) == (404, "not_found")
    assert admin.send("PUT", good, {"number": None}).json()["good"] is None
    assert shown() == (3, 2, None)


def test_a_comment_can_be_written_later(admin: Browser) -> None:
    """The content stays, but nobody has to find the right words at once."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    body = {"comment": "Taller by 2 mm"}
    changed = admin.send("PATCH", _path(project, file, "/versions/1"), body).json()
    assert changed["versions"][0]["comment"] == "Taller by 2 mm"
    assert manifest(project)["files"][0]["versions"][0]["comment"] == "Taller by 2 mm"


def test_renaming_a_file_moves_its_folder(admin: Browser) -> None:
    """Old versions keep the name they were sent with, new ones take the new name."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    add_version(admin, project, "arm.stl")
    taken = admin.send("PATCH", _path(project, file), {"name": "ARM.stl"})
    assert (taken.status_code, taken.json()["code"]) == (409, "name_taken")
    wrong = admin.send("PATCH", _path(project, file), {"name": "bracket.obj"})
    assert wrong.json()["code"] == "wrong_extension"

    body = {"name": "Wall bracket.stl", "role": "other"}
    renamed = admin.send("PATCH", _path(project, file), body).json()
    assert (renamed["name"], renamed["role"]) == ("Wall bracket.stl", "other")
    add_version(admin, project, content=TALLER, file_id=file["id"])
    names = sorted(path.name for path in (folder(project) / "Wall bracket.stl").iterdir())
    assert names == ["v001_bracket.stl", "v002_Wall bracket.stl"]
    assert not (folder(project) / "bracket.stl").exists()
    download = admin.send_raw(_path(project, file, "/versions/1/content"))
    assert download.content == CUBE

    # Only the case changes: one name for some systems, but still a change.
    assert admin.send("PATCH", _path(project, file), {"name": "wall bracket.stl"}).is_success
    assert {path.name for path in folder(project).iterdir()} >= {"wall bracket.stl", "arm.stl"}


def test_deleting_versions(admin: Browser) -> None:
    """The number is never given again, and the file goes with its last version."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    add_version(admin, project, content=TALLER)
    assert admin.send("DELETE", _path(project, file, "/versions/2")).status_code == 204
    assert not (folder(project) / "bracket.stl" / "v002_bracket.stl").exists()
    again = add_version(admin, project, content=TALLER).json()
    assert [version["number"] for version in again["versions"]] == [1, 3]

    admin.send("DELETE", _path(project, file, "/versions/3"))
    admin.send("DELETE", _path(project, file, "/versions/1"))
    assert reload(admin, project)["files"] == []
    assert not (folder(project) / "bracket.stl").exists()
    details = [entry["detail"] for entry in admin.send("GET", "/activity").json()]
    assert details[:3] == [
        "Desk lamp: bracket.stl",
        "Desk lamp: bracket.stl, v3",
        "Desk lamp: bracket.stl, v2",
    ]


def test_deleting_a_file_leaves_what_is_not_ours(admin: Browser) -> None:
    """People also use the library with their own tools."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    own = folder(project) / "bracket.stl" / "my drawing.pdf"
    own.write_bytes(b"%PDF")
    assert admin.send("DELETE", _path(project, file)).status_code == 204
    assert [path.name for path in own.parent.iterdir()] == ["my drawing.pdf"]


def test_a_file_put_there_by_hand_is_not_overwritten(admin: Browser) -> None:
    """The number is skipped instead."""
    project = new_project(admin)
    own = folder(project) / "bracket.stl" / "v001_bracket.stl"
    own.parent.mkdir()
    own.write_bytes(b"mine")
    file = add_version(admin, project).json()
    assert file["versions"][0]["number"] == 2
    assert own.read_bytes() == b"mine"


@pytest.mark.parametrize(
    ("code", "expected"),
    [(errno.ENOSPC, (507, "disk_full")), (errno.EIO, (503, "library_unavailable"))],
)
def test_a_failing_disk_loses_nothing(
    admin: Browser, monkeypatch: pytest.MonkeyPatch, code: int, expected: tuple[int, str]
) -> None:
    """The upload is still there, and can be finished once the disk is back."""
    project = new_project(admin)
    body = {"upload_id": upload(admin, project, CUBE), "name": "bracket.stl"}
    path = f"/projects/{project['id']}/files"

    def fail(_self: Path, _target: Path) -> Path:
        raise OSError(code, "failure")

    with monkeypatch.context() as broken:
        broken.setattr(Path, "rename", fail)
        answer = admin.send("POST", path, body)
    assert (answer.status_code, answer.json()["code"]) == expected
    assert reload(admin, project)["files"] == []
    assert admin.send("POST", path, body).status_code == 201


def test_an_unmounted_library_is_noticed(admin: Browser) -> None:
    """Its folder is then empty. Writing there would hide the files once it is back."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    root = get_settings().library_dir
    away = root.rename(root.with_name("away"))
    root.mkdir()
    upload_id = upload(admin, project, CUBE)
    answers = [
        admin.send(
            "POST", f"/projects/{project['id']}/files", {"upload_id": upload_id, "name": "a.stl"}
        ),
        admin.send("POST", "/projects", {"title": "Vase"}),
        admin.send("DELETE", _path(project, file)),
    ]
    assert [answer.json()["code"] for answer in answers] == ["library_unavailable"] * 3
    assert not list(root.iterdir())

    # What only concerns the database still works, and reaches the library later.
    changed = admin.send("PATCH", f"/projects/{project['id']}", {"description": "Later"})
    assert changed.status_code == 200
    root.rmdir()
    away.rename(root)
    assert manifest(project)["description"] == ""
    admin.send("PATCH", f"/projects/{project['id']}", {"status": "done"})
    assert manifest(project)["description"] == "Later"


def test_no_path_leaves_the_library() -> None:
    """The last line of defence, whatever the callers do."""
    for parts in (("..", "data"), ("a", "..", "..", "b"), ("/etc",), ("",)):
        with pytest.raises(Exception, match="leaves the library"):
            library.locate(*parts)
