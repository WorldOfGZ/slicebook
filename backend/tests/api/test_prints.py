"""The print journal: optional, and only what people write down."""

import time
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from conftest import Browser
from library import add_version, folder, manifest, new_project, picture, reload, upload
from metadata.test_readers import _bambu


def _write(browser: Browser, project: dict[str, Any], **fields: object) -> httpx2.Response:
    body = {"result": "success", **fields}
    return browser.send("POST", f"/projects/{project['id']}/prints", body)


def _journal(browser: Browser, query: str = "") -> list[dict[str, Any]]:
    return browser.send("GET", f"/prints{query}").json()


def _switch(admin: Browser, on: bool) -> None:
    settings = admin.send("GET", "/settings").json()["settings"]
    assert admin.send("PUT", "/settings", {**settings, "print_journal": on}).status_code == 200


def test_a_print_only_needs_its_result(admin: Browser) -> None:
    """Everything else can wait, or never come."""
    project = new_project(admin)
    answer = _write(admin, project)
    assert answer.status_code == 201, answer.text
    written = answer.json()
    assert (written["result"], written["version"], written["author"]) == ("success", None, "owner")
    assert written["printed_at"]
    assert _write(admin, project, result="great").status_code == 422
    assert _write(admin, project, printed_at="2026-12-21T10:00:00").status_code == 422


def test_a_print_tells_what_happened(admin: Browser) -> None:
    """With its photos, which lose their position like the others."""
    project = new_project(admin)
    file = add_version(admin, project, "plate.gcode", b"G28\n").json()
    version = {"file_id": file["id"], "number": 1}
    fields = {
        "result": "failed",
        "cause": "adhesion",
        "printed_at": "2026-12-20T18:30:00+01:00",
        "version": version,
        "plate": 2,
        "printer": "Snapmaker U1",
        "seconds": 5400,
        "grams": 12.5,
        "notes": "The corner lifted.",
    }
    written = _write(admin, project, **fields).json()
    body = {"upload_id": upload(admin, project, picture()), "print_id": written["id"]}
    photo = admin.send("POST", f"/projects/{project['id']}/photos", body).json()
    assert photo["print_id"] == written["id"]

    (seen,) = reload(admin, project)["prints"]
    assert {name: seen[name] for name in fields if name != "printed_at"} == {
        name: value for name, value in fields.items() if name != "printed_at"
    }
    assert seen["printed_at"] == "2026-12-20T17:30:00Z"
    assert (seen["file_name"], seen["number"], seen["photos"]) == ("plate.gcode", 1, [photo["id"]])
    (kept,) = manifest(project)["prints"]
    assert (kept["result"], kept["file"], kept["photos"]) == (
        "failed",
        "plate.gcode",
        ["photo.jpg"],
    )
    assert "owner" not in str(kept)

    unknown = {"upload_id": upload(admin, project, picture()), "print_id": project["id"]}
    assert admin.send("POST", f"/projects/{project['id']}/photos", unknown).status_code == 404


def test_a_print_can_be_corrected(admin: Browser) -> None:
    """A success has no cause of failure."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    written = _write(admin, project, result="failed", cause="clog").json()
    path = f"/projects/{project['id']}/prints/{written['id']}"
    body = {
        "result": "success",
        "cause": "clog",
        "version": {"file_id": file["id"], "number": 1},
    }
    changed = admin.send("PUT", path, body).json()
    assert (changed["result"], changed["cause"], changed["number"]) == ("success", None, 1)
    wrong = {**body, "version": {"file_id": file["id"], "number": 9}}
    assert admin.send("PUT", path, wrong).status_code == 404
    assert admin.send("PUT", path, {"result": "partial"}).json()["file_name"] is None


def test_a_print_outlives_its_version(admin: Browser) -> None:
    """One still knows what was printed."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    version = {"file_id": file["id"], "number": 1}
    written = _write(admin, project, version=version).json()
    admin.send("DELETE", f"/projects/{project['id']}/files/{file['id']}")
    (seen,) = reload(admin, project)["prints"]
    assert (seen["version"], seen["file_name"], seen["number"]) == (None, "bracket.stl", 1)
    path = f"/projects/{project['id']}/prints/{written['id']}"
    changed = admin.send("PUT", path, {"result": "partial"}).json()
    assert (changed["result"], changed["file_name"]) == ("partial", "bracket.stl")
    entry = admin.send("GET", "/trash").json()[0]
    admin.send("POST", f"/trash/{entry['id']}/restore")
    assert reload(admin, project)["prints"][0]["version"] == version


def test_a_deleted_print_comes_back_with_its_photos(admin: Browser) -> None:
    """Alone, and with its project."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    version = {"file_id": file["id"], "number": 1}
    written = _write(admin, project, version=version, notes="Fine").json()
    body = {"upload_id": upload(admin, project, picture()), "print_id": written["id"]}
    admin.send("POST", f"/projects/{project['id']}/photos", body)
    before = reload(admin, project)
    for path in (f"/projects/{project['id']}/prints/{written['id']}", f"/projects/{project['id']}"):
        assert admin.send("DELETE", path).status_code == 204
        assert not (folder(project) / "_attachments").exists()
        entry = admin.send("GET", "/trash").json()[0]
        if entry["kind"] == "print":
            assert entry["title"] == "bracket.stl, v1"
            # The browser writes the date: the day depends on where one is.
            assert entry["printed_at"].startswith("20")
        else:
            assert entry["printed_at"] is None
        admin.send("POST", f"/trash/{entry['id']}/restore")
        after = reload(admin, project)
        assert (after["prints"], after["photos"]) == (before["prints"], before["photos"])


def test_the_journal_shows_the_projects_one_can_see(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """The last prints first, with their project."""
    alice, bob = invite("alice"), invite("bob")
    lamp, vase = new_project(alice), new_project(admin, "Vase")
    for day, result in ((1, "success"), (3, "failed"), (2, "success")):
        _write(alice, lamp, printed_at=f"2026-12-0{day}T10:00:00Z", result=result)
    _write(admin, vase, printed_at="2026-12-04T10:00:00Z")
    assert [entry["project"] for entry in _journal(admin)] == ["Vase"] + ["Desk lamp"] * 3
    dates = [entry["print"]["printed_at"][:10] for entry in _journal(alice)]
    assert dates == ["2026-12-03", "2026-12-02", "2026-12-01"]
    assert len(_journal(alice, "?result=failed")) == 1
    assert len(_journal(alice, "?before=2026-12-02T10:00:00Z")) == 1
    assert len(_journal(alice, "?limit=2")) == 2
    assert _journal(bob) == []
    assert _write(bob, lamp).status_code == 404
    member = {"username": "bob", "role": "viewer"}
    alice.send("PUT", f"/projects/{lamp['id']}/members", member)
    assert [entry["editable"] for entry in _journal(bob)] == [False] * 3
    assert _write(bob, lamp).status_code == 403
    alice.send("PUT", f"/projects/{lamp['id']}/members", {**member, "role": "editor"})
    assert [entry["editable"] for entry in _journal(bob)] == [True] * 3
    assert all(entry["editable"] for entry in _journal(alice) + _journal(admin))


def test_the_journal_shows_what_was_printed(admin: Browser) -> None:
    """The plate, or else what stands for the version, for as long as it is there."""
    lamp = new_project(admin)
    add_version(admin, lamp, "lamp.gcode.3mf", _bambu())
    while (file := reload(admin, lamp)["files"][0])["versions"][0]["analysis"] != "done":
        time.sleep(0.05)
    version = {"file_id": file["id"], "number": 1}
    drawn = {**version, "plate": 1, "picture": None}
    for day, plate in ((3, 1), (2, 9), (1, None)):
        at = f"2026-12-0{day}T10:00:00Z"
        assert _write(admin, lamp, version=version, plate=plate, printed_at=at).status_code == 201
    _write(admin, lamp, printed_at="2026-11-30T10:00:00Z")
    assert [entry["object"] for entry in _journal(admin)] == [drawn, drawn, drawn, None]
    admin.send("DELETE", f"/projects/{lamp['id']}/files/{file['id']}")
    assert [entry["object"] for entry in _journal(admin)] == [None] * 4


def test_the_journal_can_be_switched_off(admin: Browser) -> None:
    """What was written is kept, out of sight."""
    assert admin.send("GET", "/session").json()["journal"] == "unused"
    project = new_project(admin)
    written = _write(admin, project).json()
    assert admin.send("GET", "/session").json()["journal"] == "used"
    _switch(admin, on=False)
    assert admin.send("GET", "/session").json()["journal"] == "off"
    assert (reload(admin, project)["prints"], _journal(admin)) == ([], [])
    costs = f"/projects/{project['id']}/prints/costs"
    for refused in (_write(admin, project), admin.send("POST", costs)):
        assert (refused.status_code, refused.json()["code"]) == (409, "journal_off")
    _switch(admin, on=True)
    assert reload(admin, project)["prints"] == [written]


def test_recent_files(admin: Browser, invite: Callable[..., Browser]) -> None:
    """One line for each file, with its last version."""
    alice = invite("alice")
    lamp, vase = new_project(admin), new_project(alice, "Vase")
    add_version(admin, lamp, "arm.stl", comment="First")
    add_version(alice, vase, "vase.stl")
    add_version(admin, lamp, "arm.stl", comment="Stronger")
    recent = admin.send("GET", "/recent-files").json()
    seen = [(one["project"], one["name"], one["number"], one["comment"]) for one in recent]
    assert seen == [("Desk lamp", "arm.stl", 2, "Stronger"), ("Vase", "vase.stl", 1, "")]
    assert [one["name"] for one in alice.send("GET", "/recent-files").json()] == ["vase.stl"]
    assert len(admin.send("GET", "/recent-files?limit=1").json()) == 1


@pytest.mark.parametrize("wrong", [{"seconds": 0}, {"grams": -1}, {"plate": 0}, {"cause": "bad"}])
def test_numbers_make_sense(admin: Browser, wrong: dict[str, object]) -> None:
    """Or nothing is written."""
    assert _write(admin, new_project(admin), **wrong).status_code == 422
