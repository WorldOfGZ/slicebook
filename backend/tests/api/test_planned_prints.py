"""What is to be printed: one list, that goes down by itself and commands nothing."""

import time
from collections.abc import Callable
from typing import Any

import httpx2
from conftest import Browser
from library import CUBE, TALLER, add_version, new_project, plate_of, reload
from metadata.test_readers import _bambu


def _read(admin: Browser, project: dict[str, Any], name: str, content: bytes) -> dict[str, Any]:
    """Add a file, and wait until the server has read what it says."""
    file = add_version(admin, project, name, content).json()
    for _ in range(400):
        found = {one["id"]: one for one in reload(admin, project)["files"]}[file["id"]]
        if found["versions"][-1]["analysis"] != "pending":
            return found
        time.sleep(0.05)
    raise AssertionError("never read")


def _want(
    browser: Browser, project: dict[str, Any], file: dict[str, Any], number: int = 1, **more: object
) -> httpx2.Response:
    body = {"version": {"file_id": file["id"], "number": number}, **more}
    return browser.send("POST", f"/projects/{project['id']}/planned", body)


def _list(browser: Browser) -> list[dict[str, Any]]:
    return browser.send("GET", "/planned").json()


def _left(browser: Browser) -> list[int]:
    return [one["copies"] for one in _list(browser)]


def _print(
    browser: Browser,
    project: dict[str, Any],
    file: dict[str, Any],
    number: int = 1,
    result: str = "success",
    **more: object,
) -> dict[str, Any]:
    version = {"file_id": file["id"], "number": number}
    body = {"result": result, "version": version, **more}
    answer = browser.send("POST", f"/projects/{project['id']}/prints", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def _journal(admin: Browser, on: bool) -> None:
    settings = admin.send("GET", "/settings").json()["settings"]
    assert admin.send("PUT", "/settings", {**settings, "print_journal": on}).status_code == 200


def test_a_line_says_what_it_takes(admin: Browser) -> None:
    """Which file, how many times, and with what: enough to choose without opening the project."""
    assert admin.send("GET", "/session").json()["planned"] is False
    project = new_project(admin)
    file = _read(admin, project, "arm.gcode", plate_of(("arm", 40)))
    answer = _want(admin, project, file, copies=2)
    assert answer.status_code == 201, answer.text
    version = {"file_id": file["id"], "number": 1}
    planned = {"id": answer.json()["id"], "version": version, "plate": None, "copies": 2}
    assert answer.json() == planned

    (line,) = _list(admin)
    assert {name: line[name] for name in planned} == planned
    assert (line["project"], line["file_name"], line["editable"]) == (
        "Desk lamp",
        "arm.gcode",
        True,
    )
    assert (line["takes"]["seconds"], line["takes"]["grams"]) == (3600, 40)
    assert line["takes"]["filaments"][0]["type"] == "PLA"
    assert (line["last"], line["good"]) == (None, None)
    assert reload(admin, project)["planned"] == [planned]
    assert admin.send("GET", "/session").json()["planned"] is True


def test_the_same_thing_twice_is_one_line(admin: Browser) -> None:
    """Up to a number that nobody prints by hand."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    other = add_version(admin, project, "base.stl", TALLER).json()
    for one in (file, other, file):
        _want(admin, project, one)
    assert [(one["file_name"], one["copies"]) for one in _list(admin)] == [
        ("bracket.stl", 2),
        ("base.stl", 1),
    ]
    assert _want(admin, project, file, copies=99).json()["copies"] == 99
    assert _want(admin, project, file, copies=100).status_code == 422
    assert _want(admin, project, file, copies=0).status_code == 422
    assert _want(admin, project, file, 7).status_code == 404


def test_each_plate_has_its_line(admin: Browser) -> None:
    """A project of a slicer holds several, and one prints them one by one."""
    project = new_project(admin)
    file = _read(admin, project, "lamp.gcode.3mf", _bambu())
    assert _want(admin, project, file).status_code == 404
    assert _want(admin, project, file, plate=3).status_code == 404
    for plate in (1, 2):
        assert _want(admin, project, file, plate=plate).json()["plate"] == plate
    first, second = _list(admin)
    assert (first["takes"]["name"], first["takes"]["grams"]) == ("Arms", 41.2)
    assert first["object"]["plate"] == 1
    assert (second["takes"]["number"], second["object"]["plate"]) == (2, 1)

    # Of a print that does not say its plate, nobody knows which one it was.
    _print(admin, project, file)
    assert _left(admin) == [1, 1]
    _print(admin, project, file, plate=2)
    (line,) = _list(admin)
    assert (line["plate"], line["last"]) == (1, None)


def test_a_good_print_counts_once(admin: Browser) -> None:
    """One that failed is still to be printed."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    _want(admin, project, file, copies=2)
    for result in ("failed", "partial"):
        _print(admin, project, file, result=result)
    assert _left(admin) == [2]
    # Written down today, and printed long before anyone asked for it.
    _print(admin, project, file, printed_at="2026-01-02T10:00:00Z")
    assert _left(admin) == [2]
    _print(admin, project, file)
    assert _left(admin) == [1]
    _print(admin, project, file)
    assert _left(admin) == []
    # And nothing below zero.
    _print(admin, project, file)
    assert admin.send("GET", "/session").json()["planned"] is False


def test_a_print_without_a_file_says_nothing(admin: Browser) -> None:
    """It could be anything."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    _want(admin, project, file)
    path = f"/projects/{project['id']}/prints"
    assert admin.send("POST", path, {"result": "success"}).status_code == 201
    assert _left(admin) == [1]


def test_another_version_of_the_file_does(admin: Browser) -> None:
    """What people wanted is the object. The version that they asked for comes first."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    add_version(admin, project, content=TALLER, file_id=file["id"])
    _want(admin, project, file, 1)
    _want(admin, project, file, 2)
    _print(admin, project, file, 2)
    (line,) = _list(admin)
    assert line["version"]["number"] == 1
    _print(admin, project, file, 2)
    assert _list(admin) == []


def test_a_sliced_file_counts_for_what_it_was_made_from(admin: Browser) -> None:
    """An object is often wanted before it is sliced."""
    project = new_project(admin)
    arm = add_version(admin, project, "arm.stl", CUBE).json()
    base = add_version(admin, project, "base.stl", TALLER).json()
    other = add_version(admin, project, "shade.stl", CUBE + b"\n").json()
    for one in (arm, base, other):
        _want(admin, project, one)
    plate = add_version(admin, project, "plate.gcode", b"G28\n").json()
    path = f"/projects/{project['id']}/files/{plate['id']}/versions/1/sources"
    sources = [{"file_id": one["id"], "number": 1} for one in (arm, base)]
    assert admin.send("PUT", path, {"sources": sources}).status_code == 200
    _print(admin, project, plate)
    assert [one["file_name"] for one in _list(admin)] == ["shade.stl"]


def test_a_line_tells_how_it_went(admin: Browser) -> None:
    """The last good print knows more than the last one."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    add_version(admin, project, content=TALLER, file_id=file["id"])
    _print(admin, project, file, notes="Slower", printed_at="2026-01-02T10:00:00Z")
    _print(admin, project, file, result="failed", printed_at="2026-01-03T10:00:00Z")
    _print(admin, project, file, 2, notes="Another one")
    _want(admin, project, file, 1)
    (line,) = _list(admin)
    assert line["last"]["notes"] == "Slower"
    path = f"/projects/{project['id']}/files/{file['id']}/good"
    assert admin.send("PUT", path, {"number": 2}).status_code == 200
    assert _list(admin)[0]["good"] == 2


def test_the_number_is_corrected_by_hand(admin: Browser) -> None:
    """And a line is taken off, without going through the trash."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    line = _want(admin, project, file).json()
    path = f"/projects/{project['id']}/planned/{line['id']}"
    assert admin.send("PUT", path, {"copies": 4}).status_code == 204
    assert _left(admin) == [4]
    assert admin.send("PUT", path, {"copies": 0}).status_code == 422
    elsewhere = f"/projects/{new_project(admin, 'Other')['id']}/planned/{line['id']}"
    assert admin.send("PUT", elsewhere, {"copies": 4}).status_code == 404
    assert admin.send("DELETE", elsewhere).status_code == 404
    assert admin.send("DELETE", path).status_code == 204
    assert admin.send("DELETE", path).status_code == 404
    assert _list(admin) == []
    assert admin.send("GET", "/trash").json() == []


def test_what_is_deleted_is_not_to_be_printed(admin: Browser) -> None:
    """A version, a file or a whole project, also when it comes back."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    add_version(admin, project, content=TALLER, file_id=file["id"])
    _want(admin, project, file, 1)
    _want(admin, project, file, 2)
    path = f"/projects/{project['id']}"
    assert admin.send("DELETE", f"{path}/files/{file['id']}/versions/1").status_code == 204
    assert [one["version"]["number"] for one in _list(admin)] == [2]
    assert admin.send("DELETE", path).status_code == 204
    assert _list(admin) == []
    entry = admin.send("GET", "/trash").json()[0]
    admin.send("POST", f"/trash/{entry['id']}/restore")
    assert reload(admin, project)["planned"] == []


def test_everyone_sees_the_list_of_their_projects(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """One list for the house, and nothing of a project that one cannot open."""
    ours, mine = new_project(admin, "Ours"), new_project(admin, "Mine")
    files = [add_version(admin, one).json() for one in (ours, mine)]
    guest = invite("guest")
    member = {"username": "guest", "role": "viewer"}
    assert admin.send("PUT", f"/projects/{ours['id']}/members", member).status_code == 200
    assert guest.send("GET", "/session").json()["planned"] is False
    for project, file in zip((ours, mine), files, strict=True):
        _want(admin, project, file)
    (line,) = _list(guest)
    assert (line["project"], line["editable"]) == ("Ours", False)
    assert guest.send("GET", "/session").json()["planned"] is True

    path = f"/projects/{ours['id']}/planned/{line['id']}"
    assert _want(guest, ours, files[0]).status_code == 403
    assert guest.send("PUT", path, {"copies": 3}).status_code == 403
    assert guest.send("DELETE", path).status_code == 403
    assert _want(guest, mine, files[1]).status_code == 404
    member["role"] = "editor"
    admin.send("PUT", f"/projects/{ours['id']}/members", member)
    assert guest.send("PUT", path, {"copies": 3}).status_code == 204
    assert _left(admin) == [3, 1]


def test_no_list_without_a_journal(admin: Browser) -> None:
    """Nothing would ever take a line off. What was asked for is hidden, and not lost."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    line = _want(admin, project, file).json()
    _journal(admin, on=False)
    assert _list(admin) == []
    assert reload(admin, project)["planned"] == []
    assert admin.send("GET", "/session").json()["planned"] is False
    path = f"/projects/{project['id']}/planned/{line['id']}"
    refused = (
        _want(admin, project, file),
        admin.send("PUT", path, {"copies": 2}),
        admin.send("DELETE", path),
    )
    assert [(one.status_code, one.json()["code"]) for one in refused] == [(409, "journal_off")] * 3
    _journal(admin, on=True)
    assert _left(admin) == [1]


def test_wanting_something_does_not_change_the_project(admin: Browser) -> None:
    """The library keeps what was made, and not what someone thinks of making."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    before = reload(admin, project)["updated_at"]
    _want(admin, project, file)
    assert reload(admin, project)["updated_at"] == before
