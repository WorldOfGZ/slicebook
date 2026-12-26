"""What someone with bad intentions would try. Each test is an attack that must fail."""

import io
import os
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any
from uuid import uuid4

import pytest
from conftest import PASSWORD, Browser
from fastapi.testclient import TestClient
from library import CUBE, add_version, allow_sharing, new_project, picture, reload, upload
from PIL import Image
from sqlalchemy.exc import IntegrityError

from slicebook.core import crypto, limits
from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.core.errors import AppError
from slicebook.models import Role, User
from slicebook.services import accounts, analysis, two_step


@pytest.fixture
def visitor(client: TestClient) -> TestClient:
    """Someone without an account, nor any cookie."""
    return TestClient(client.app, raise_server_exceptions=False)


def _token(owner: Browser, browser: Callable[..., Browser], **fields: object) -> Browser:
    secret = owner.send("POST", "/me/tokens", {"name": "script", **fields}).json()["secret"]
    return browser(headers={"Authorization": f"Bearer {secret}"})


def _id(browser: Browser) -> str:
    return browser.send("GET", "/me").json()["id"]


# A token that was stolen


def test_a_stolen_token_does_not_become_an_account(
    admin: Browser, invite: Callable[..., Browser], browser: Callable[..., Browser]
) -> None:
    """It ends with its date or when it is revoked. An account or a password would stay."""
    bob = _id(invite("bob"))
    script = _token(admin, browser, scope="admin")
    me = _id(admin)
    for method, path, body in (
        ("POST", "/links", {"user_id": me}),
        ("POST", "/links", {"role": "admin"}),
        ("DELETE", f"/users/{me}/two-step", None),
        ("PATCH", f"/users/{bob}", {"role": "admin"}),
        ("DELETE", f"/users/{bob}", None),
        ("POST", f"/users/{bob}/export", None),
    ):
        refused = script.send(method, path, body)
        assert (refused.status_code, refused.json()["code"]) == (403, "forbidden"), path
    # It can still do what scripts are for.
    assert [one["username"] for one in script.send("GET", "/users").json()] == ["bob", "owner"]
    assert script.send("GET", "/settings").status_code == 200


def test_made_up_tokens_share_one_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise a new one for each request would never be stopped."""
    monkeypatch.setattr(limits, "requests", limits.Limiter(5, 60))
    seen = [
        client.get("/api/v1/me", headers={"Authorization": f"Bearer sb_{n}"}).status_code
        for n in range(8)
    ]
    assert seen == [401] * 5 + [429] * 3


# Someone who was sent away


@pytest.mark.parametrize("how", ["removed", "demoted", "disabled"])
def test_a_link_stops_with_the_rights_of_who_made_it(
    admin: Browser, invite: Callable[..., Browser], visitor: TestClient, how: str
) -> None:
    """Someone who is sent away must not keep a way in through a link of their own."""
    alice = invite("alice")
    project = new_project(admin)
    add_version(admin, project)
    members = f"/projects/{project['id']}/members"
    admin.send("PUT", members, {"username": "alice", "role": "owner"})
    allow_sharing()
    link = alice.send("POST", f"/projects/{project['id']}/shares", {}).json()["path"]
    assert visitor.get(f"{link}/data").status_code == 200

    account = f"/users/{_id(alice)}"
    if how == "removed":
        admin.send("DELETE", f"{members}/{_id(alice)}")
    elif how == "demoted":
        admin.send("PUT", members, {"username": "alice", "role": "editor"})
    else:
        admin.send("PATCH", account, {"active": False})
    assert visitor.get(f"{link}/data").status_code == 404
    # Its owner sees that it does not work, and it comes back with the rights.
    shares = admin.send("GET", f"/projects/{project['id']}/shares").json()
    assert [one["works"] for one in shares] == [False]
    admin.send("PATCH", account, {"active": True})
    admin.send("PUT", members, {"username": "alice", "role": "owner"})
    assert visitor.get(f"{link}/data").status_code == 200


# Input that nobody types


def test_odd_digits_are_only_wrong(admin: Browser, visitor: TestClient) -> None:
    """Some characters are digits for Python and for nobody else."""
    project = new_project(admin)
    add_version(admin, project)
    body = {"password": "open sesame"}
    allow_sharing()
    link = admin.send("POST", f"/projects/{project['id']}/shares", body).json()["path"]
    for key in ("\u00b2.x", "99999999999.\u00e9", "\u0663.\u0663", ".", "9" * 200):
        answer = visitor.get(f"{link}/data", params={"key": key})
        assert (answer.status_code, answer.json()["code"]) == (401, "password_required"), key
    with open_database() as db:
        user = db.query(User).one()
        user.totp_secret = crypto.encrypt(two_step.new_secret())
        db.commit()
    for code in ("\u0661\u0662\u0663\u0664\u0665\u0666", "\u00b2" * 6):
        answer = admin.sign_in("owner", PASSWORD, code)
        assert (answer.status_code, answer.json()["code"]) == (401, "wrong_code"), code


def _huge_photo() -> bytes:
    """A few hundred bytes that say they are 55000 pixels wide and high."""
    small = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(small, "JPEG", progressive=True)
    content = bytearray(small.getvalue())
    at = content.index(b"\xff\xc2") + 5
    content[at : at + 4] = (55_000).to_bytes(2) * 2
    return bytes(content)


def test_a_small_photo_cannot_fill_the_memory(admin: Browser) -> None:
    """A progressive JPEG keeps every point in memory, even to be read at an eighth of its size."""
    project = new_project(admin)
    body = {"upload_id": upload(admin, project, _huge_photo())}
    before = time.monotonic()
    answer = admin.send("POST", f"/projects/{project['id']}/photos", body)
    assert (answer.status_code, answer.json()["code"]) == (422, "unreadable_photo")
    assert time.monotonic() - before < 5


def test_a_file_cannot_say_too_much(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its details go with every page that shows it."""
    project = new_project(admin)
    monkeypatch.setattr(analysis.isolated, "run", lambda *_a, **_k: b'"' + b"x" * 5_000_000 + b'"')
    add_version(admin, project, "plate.gcode", b"; generated by someone\nG1 X1\n")
    version: dict[str, Any] = {}
    for _ in range(100):
        version = reload(admin, project)["files"][0]["versions"][0]
        if version["analysis"] != "pending":
            break
        time.sleep(0.05)
    assert (version["analysis"], version["details"]) == ("failed", None)


# What stays on the server


def test_errors_of_the_database_hold_no_data(admin: Browser) -> None:
    """They go to the logs, where the names of people and files have nothing to do."""
    with open_database() as db:
        db.add(User(username="owner", password_hash="a-secret-hash", role=Role.MEMBER))  # noqa: S106
        with pytest.raises(IntegrityError) as failure:
            db.flush()
    assert "owner" not in str(failure.value)
    assert "a-secret-hash" not in str(failure.value)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has other permissions")
def test_nobody_else_on_the_host_reads_the_database(admin: Browser) -> None:
    """It holds the accounts, and the names of everything."""
    for path in get_settings().data_dir.glob("slicebook.db*"):
        assert path.stat().st_mode & 0o077 == 0, path.name


def test_the_key_is_made_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two first requests at the same time must not use a key that is not written yet."""
    real = os.open

    def slow(*arguments: Any, **more: Any) -> int:
        opened = real(*arguments, **more)
        time.sleep(0.05)
        return opened

    get_settings().key_path.unlink(missing_ok=True)
    crypto._key.cache_clear()
    monkeypatch.setattr(os, "open", slow)
    start = Barrier(4)

    def ask() -> str:
        start.wait()
        return crypto.fingerprint("test", "secret")

    with ThreadPoolExecutor(4) as pool:
        answers = {future.result() for future in [pool.submit(ask) for _ in range(4)]}
    assert len(answers) == 1
    assert len(get_settings().key_path.read_bytes()) == 44


def test_two_administrators_cannot_remove_each_other(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """At the same time, each would be allowed to: nobody would be left."""
    ids = [_id(admin), _id(invite("alice", "admin"))]
    start = Barrier(2)

    def demote(actor_id: str, user_id: str) -> bool:
        with open_database() as db:
            people = {str(one.id): one for one in db.query(User)}
            actor, user = people[actor_id], people[user_id]
            start.wait()
            try:
                accounts.change(db, user, actor, Role.MEMBER, None)
            except AppError:
                return False
            return True

    with ThreadPoolExecutor(2) as pool:
        done = [pool.submit(demote, *pair) for pair in (ids, ids[::-1])]
        assert sorted(future.result() for future in done) == [False, True]


# Every route of a project, for everyone

_READS = {"get"}
# What someone who only looks can do besides reading.
_VIEWER = {
    ("post", "/projects/{project_id}/files/{file_id}/versions/{number}/handover"),
}
_OWNER = {
    # Anyone can also leave by themselves: see test_projects.py.
    ("delete", "/projects/{project_id}/members/{user_id}"),
    ("delete", "/projects/{project_id}"),
    ("put", "/projects/{project_id}/members"),
    ("get", "/projects/{project_id}/shares"),
    ("post", "/projects/{project_id}/shares"),
    ("delete", "/projects/{project_id}/shares/{share_id}"),
}
_EDITOR_READS = {("get", "/projects/{project_id}/uploads/{upload_id}")}


def test_every_route_of_a_project_checks_who_asks(
    admin: Browser, invite: Callable[..., Browser], browser: Callable[..., Browser]
) -> None:
    """A new route is tested without anyone thinking of it: who is refused does not depend on it."""
    project, other = new_project(admin), new_project(admin, "Other")
    people = {"stranger": invite("stranger")}
    for role in ("viewer", "editor"):
        people[role] = invite(role)
        body = {"username": role, "role": role}
        admin.send("PUT", f"/projects/{project['id']}/members", body)
    people["reader"] = _token(admin, browser, scope="read")
    people["elsewhere"] = _token(admin, browser, scope="write", project_id=other["id"])
    routes = [
        (method, path.removeprefix("/api/v1"))
        for path, methods in admin.http.get("/api/v1/openapi.json").json()["paths"].items()
        for method in methods
        if path.startswith("/api/v1/projects/{project_id}")
    ]
    assert len(routes) > 30

    def ask(who: str, method: str, path: str) -> int:
        address = path.replace("{project_id}", project["id"]).replace("{number}", "1")
        while "{" in address:
            start, end = address.index("{"), address.index("}") + 1
            address = address[:start] + str(uuid4()) + address[end:]
        # Without a body: whoever is allowed gets no further than its check.
        return people[who].http.request(method.upper(), f"/api/v1{address}").status_code

    for method, path in routes:
        route = (method, path)
        assert ask("stranger", method, path) == 404, route
        assert ask("elsewhere", method, path) == 403, route
        if route in _OWNER:
            assert ask("viewer", method, path) == ask("editor", method, path) == 403, route
        elif method not in _READS | _EDITOR_READS and route not in _VIEWER:
            assert ask("viewer", method, path) == 403, route
            assert ask("editor", method, path) != 403, route
        else:
            assert ask("editor", method, path) != 403, route
        if method not in _READS:
            assert ask("reader", method, path) == 403, route


def test_what_is_in_one_project_is_not_reached_through_another(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Its address holds both: the project that is checked must be the one that is read."""
    mine, theirs = new_project(admin, "Private"), new_project(invite("eve"), "Mine")
    file = add_version(admin, mine).json()
    base = f"/projects/{mine['id']}"
    photo = admin.send("POST", f"{base}/photos", {"upload_id": upload(admin, mine, picture())})
    note = admin.send("POST", f"{base}/notes", {"title": "Private", "content": "words"}).json()
    allow_sharing()
    share = admin.send("POST", f"{base}/shares", {}).json()["share"]
    waiting = upload(admin, mine, CUBE)
    eve = invite("eve2")
    through = new_project(eve, "Through")
    assert theirs["id"] != through["id"]
    for method, path, body in (
        ("GET", f"files/{file['id']}/versions/1/content", None),
        ("GET", f"files/{file['id']}/versions/1/picture", None),
        ("POST", f"files/{file['id']}/versions/1/handover", None),
        ("POST", f"files/{file['id']}/versions/1/restore", None),
        ("DELETE", f"files/{file['id']}", None),
        ("GET", f"photos/{photo.json()['id']}/content", None),
        ("GET", f"photos/{photo.json()['id']}/preview", None),
        ("DELETE", f"photos/{photo.json()['id']}", None),
        ("PUT", f"notes/{note['id']}", {"title": "x", "content": "x", "revision": 1}),
        ("DELETE", f"notes/{note['id']}", None),
        ("DELETE", f"shares/{share['id']}", None),
        ("GET", f"uploads/{waiting}", None),
        ("POST", "files", {"upload_id": waiting, "name": "mine.stl"}),
        ("POST", "photos", {"upload_id": waiting}),
        ("POST", "shares", {"version": {"file_id": file["id"], "number": 1}}),
        ("POST", "prints", {"result": "success", "version": {"file_id": file["id"], "number": 1}}),
    ):
        answer = eve.send(method, f"/projects/{through['id']}/{path}", body)
        assert answer.status_code == 404, f"{method} {path}: {answer.text}"
    assert len(reload(admin, mine)["files"]) == 1
