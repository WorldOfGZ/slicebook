"""What stays out of reach: of a token made for one project, and of who is not in a project."""

import time
from collections.abc import Callable
from typing import Any

import pytest
from api.test_printers import _add, _end, _memory, _offers, forget_printers, u1
from conftest import PASSWORD, Browser
from integrations.moonraker import FakePrinter
from library import CUBE, TALLER, add_version, allow_sharing, new_project, reload, upload
from sqlalchemy import update

from slicebook.core.database import open_database
from slicebook.models import ProjectMember, ProjectRole
from slicebook.services import copies

__all__ = ["forget_printers", "u1"]


@pytest.fixture
def script(admin: Browser, browser: Callable[..., Browser]) -> Callable[[dict[str, Any]], Browser]:
    """A program with a token of the owner, made for one project."""

    def make(project: dict[str, Any]) -> Browser:
        admin.send("POST", "/me/confirm", {"password": PASSWORD})
        body = {"name": "script", "scope": "write", "project_id": project["id"]}
        secret = admin.send("POST", "/me/tokens", body).json()["secret"]
        return browser(headers={"Authorization": f"Bearer {secret}"})

    return make


type Script = Callable[[dict[str, Any]], Browser]


def _copy(browser: Browser, project: dict[str, Any], content: bytes) -> dict[str, Any] | None:
    sent = upload(browser, project, content)
    answer = browser.send("GET", f"/projects/{project['id']}/uploads/{sent}/copy")
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_token_does_not_look_for_a_content_elsewhere(admin: Browser, script: Script) -> None:
    """It would learn the title of another project, and the names of its files."""
    lamp, secret = new_project(admin), new_project(admin, "Secret")
    add_version(admin, secret, "gift.stl")
    limited = script(lamp)
    assert _copy(limited, lamp, CUBE) is None
    found = _copy(admin, lamp, CUBE)
    assert found
    assert found["project"] == "Secret"
    # In its own project, it is told.
    add_version(admin, lamp, "arm.stl")
    found = _copy(limited, lamp, CUBE)
    assert found
    assert (found["project"], found["file"]) == ("Desk lamp", "arm.stl")


def test_the_time_of_an_answer_tells_nothing_either(
    admin: Browser, invite: Callable[..., Browser], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file is only read when something that the account sees has its size."""
    bob = invite("bob")
    add_version(admin, new_project(admin, "Secret"), "gift.stl")
    mine = new_project(bob, "Mine")
    add_version(bob, mine, "other.stl", TALLER)
    monkeypatch.setattr(copies.hashlib, "file_digest", lambda *_all: pytest.fail("read"))
    assert _copy(bob, mine, CUBE) is None


def test_a_token_does_not_change_what_projects_share(admin: Browser, script: Script) -> None:
    """The price of an article is the one of every project."""
    lamp, vase = new_project(admin), new_project(admin, "Vase")
    screw = {"name": "M3 screw", "quantity": 2, "price": 0.1}
    assert admin.send("POST", f"/projects/{vase['id']}/hardware", screw).status_code == 201
    free = {"name": "Washer", "quantity": 1}
    assert admin.send("POST", f"/projects/{vase['id']}/hardware", free).status_code == 201
    limited, path = script(lamp), f"/projects/{lamp['id']}/hardware"
    for wanted in ({**screw, "price": 9}, {**free, "price": 9}):
        answer = limited.send("POST", path, wanted)
        assert (answer.status_code, answer.json()["code"]) == (403, "forbidden")
    # It can take it all the same, and describe one that nobody had.
    assert limited.send("POST", path, {"name": "m3 SCREW", "quantity": 1}).status_code == 201
    line = limited.send("POST", path, screw).json()
    assert line["quantity"] == 3
    assert limited.send("PUT", f"{path}/{line['id']}", {**screw, "price": 9}).status_code == 403
    assert (
        limited.send("POST", path, {"name": "Knob", "quantity": 1, "price": 2}).status_code == 201
    )
    prices = {one["name"]: one["price"] for one in reload(admin, vase)["hardware"]}
    assert prices == {"M3 screw": 0.1, "Washer": None}


def test_a_token_only_reads_the_jobs_of_its_project(
    admin: Browser, script: Script, u1: FakePrinter
) -> None:
    """When a printer works, and for how long, is about the people of the other projects."""
    lamp, secret = new_project(admin, "Lamp"), new_project(admin, "Secret")
    add_version(admin, lamp, "shade.stl")
    add_version(admin, secret, "gift.stl", TALLER)
    _add(admin, u1)
    for name in ("shade_PLA_1h.gcode", "gift_PLA_1h.gcode", "something_PLA_1h.gcode"):
        u1.start(name)
        # The jobs of a printer are told apart by their dates.
        u1.end("completed", at=time.time() - 1)
        _end(u1)
    limited = script(lamp)
    assert len(_memory(admin, lamp)["jobs"]) == 3
    (job,) = _memory(limited, lamp)["jobs"]
    offers = {one["project"]: one["id"] for one in _offers(admin)}
    assert job["offer"] == offers["Lamp"]
    # Nor does it answer the offer of another one.
    path = f"/projects/{lamp['id']}/prints"
    body = {"result": "success", "offer": offers["Secret"]}
    assert limited.send("POST", path, body).status_code == 201
    assert {one["project"] for one in _offers(admin)} == {"Lamp", "Secret"}
    assert limited.send("POST", path, {**body, "offer": offers["Lamp"]}).status_code == 201
    assert {one["project"] for one in _offers(admin)} == {"Secret"}


def test_a_printer_that_is_away_is_not_named_to_a_token(
    admin: Browser, script: Script, u1: FakePrinter
) -> None:
    """It is not in the project either."""
    lamp = new_project(admin, "Lamp")
    _add(admin, u1)
    u1.mood = 503
    assert _memory(admin, lamp)["away"] == ["U1"]
    assert _memory(script(lamp), lamp) == {"jobs": [], "away": []}


# Of who is not in a project, or not any more


def test_a_number_does_not_tell_that_a_title_is_taken(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """The folder of a second project of the same title has one."""
    add_version(admin, new_project(admin, "Gift"), "ring.stl")
    bob = invite("bob")
    mine = new_project(bob, "Gift")
    assert mine["folder"] is None
    assert reload(admin, mine)["folder"] == "gift-2"
    assert bob.send("PATCH", f"/projects/{mine['id']}", {"title": "Gift!"}).json()["folder"] is None
    add_version(bob, mine)
    answer = bob.send_raw(f"/projects/{mine['id']}/export")
    assert 'filename="gift.zip"' in answer.headers["Content-Disposition"]
    assert b"gift-2" not in answer.content
    allow_sharing()
    link = bob.send("POST", f"/projects/{mine['id']}/shares", {"name": "x"}).json()["path"]
    shared = bob.http.get(f"{link}/all")
    assert shared.status_code == 200, shared.text
    assert 'filename="gift.zip"' in shared.headers["Content-Disposition"]


def test_an_account_that_only_views_owns_no_link(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Whatever the project still says of it."""
    bob = invite("bob")
    project = new_project(bob, "Mine")
    allow_sharing()
    assert bob.send("POST", f"/projects/{project['id']}/shares", {"name": "x"}).status_code == 201
    assert len(bob.send("GET", "/shares").json()) == 1
    account = next(one for one in admin.send("GET", "/users").json() if one["username"] == "bob")
    changed = admin.send("PATCH", f"/users/{account['id']}", {"role": "viewer"})
    assert changed.status_code == 200, changed.text
    assert bob.send("GET", f"/projects/{project['id']}/shares").status_code == 403
    assert bob.send("GET", "/shares").json() == []


def test_the_export_does_not_follow_a_project_that_someone_left(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """The links are theirs. The title that others gave since is not."""
    bob = invite("bob")
    project = new_project(admin, "Shared")
    allow_sharing()
    path = f"/projects/{project['id']}"
    admin.send("PUT", f"{path}/members", {"username": "bob", "role": "owner"})
    assert bob.send("POST", f"{path}/shares", {"name": "For Zoe"}).status_code == 201
    (link,) = bob.send("GET", "/me/export").json()["shares"]
    assert (link["project"], link["name"]) == ("Shared", "For Zoe")
    with open_database() as db:
        db.execute(update(ProjectMember).values(role=ProjectRole.EDITOR))
        db.commit()
    member = next(one for one in reload(admin, project)["members"] if one["username"] == "bob")
    assert admin.send("DELETE", f"{path}/members/{member['user_id']}").status_code == 204
    admin.send("PATCH", path, {"title": "Something new"})
    (link,) = bob.send("GET", "/me/export").json()["shares"]
    assert (link["project"], link["name"]) == (None, "For Zoe")


def test_a_place_says_whose_project_it_is(admin: Browser, invite: Callable[..., Browser]) -> None:
    """Someone can let anyone in a project whose files have the names that they will send."""
    bob = invite("bob")
    trap = new_project(bob, "Trap")
    add_version(bob, trap, "arm.stl")
    member = {"username": "owner", "role": "owner"}
    bob.send("PUT", f"/projects/{trap['id']}/members", member)
    add_version(admin, new_project(admin, "Mine"), "leg.stl")

    def places(name: str) -> list[tuple[str, bool]]:
        answer = admin.send("POST", "/waiting/uploads", {"size": len(TALLER)}).json()
        path = f"/api/v1/waiting/uploads/{answer['id']}"
        headers = {"Content-Type": "application/octet-stream"}
        admin.http.put(path, params={"offset": 0}, content=TALLER, headers=headers)
        file = admin.send("POST", "/waiting", {"upload_id": answer["id"], "name": name}).json()
        return [(place["project"], place["mine"]) for place in file["places"]]

    assert places("arm_v2.stl") == [("Trap", False)]
    assert places("leg_v2.stl") == [("Mine", True)]
