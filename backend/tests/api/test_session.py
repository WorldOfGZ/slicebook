"""First account, signing in and out."""

import uuid
from collections.abc import Callable
from datetime import timedelta

import pytest
from conftest import PASSWORD, Browser
from fastapi.testclient import TestClient
from sqlalchemy import select

from slicebook.core import limits
from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.main import create_app
from slicebook.models import WebSession
from slicebook.services import sessions


def _setup_code() -> str:
    return get_settings().setup_code_path.read_text(encoding="ascii")


def _set_up(browser: Browser, code: str, password: str = PASSWORD) -> str:
    """The error code, or the state once signed in."""
    body = {"code": code, "username": "owner", "password": password}
    answer = browser.send("POST", "/setup", body).json()
    return answer.get("code") or answer["state"]


def test_a_new_instance_belongs_to_whoever_has_the_code(browser: Callable[..., Browser]) -> None:
    """The first account needs the code of the logs, and becomes an administrator."""
    owner = browser()
    assert owner.send("GET", "/session").json()["state"] == "setup"
    assert _set_up(owner, "AAAA-AAAA-AAAA") == "wrong_setup_code"
    assert _set_up(owner, _setup_code().lower().replace("-", " ")) == "signed_in"
    state = owner.send("GET", "/session").json()
    assert (state["state"], state["account"]["role"]) == ("signed_in", "admin")
    assert browser().send("GET", "/session").json()["state"] == "signed_out"


def test_the_setup_code_is_worth_nothing_afterwards(browser: Callable[..., Browser]) -> None:
    """Nobody can come back later with an old log."""
    code = _setup_code()
    _set_up(browser(), code)
    assert not get_settings().setup_code_path.exists()
    assert _set_up(browser(), code) == "already_set_up"


def test_the_setup_code_survives_a_restart(client: TestClient) -> None:
    """Otherwise the code just read in the logs may already be wrong."""
    before = _setup_code()
    with TestClient(create_app()):
        assert _setup_code() == before


@pytest.mark.parametrize("password", ["short", "x" * 7, "x" * 257])
def test_a_password_has_a_length_and_no_other_rule(
    browser: Callable[..., Browser], password: str
) -> None:
    """Eight characters at least, and a limit so that hashing stays cheap."""
    assert _set_up(browser(), _setup_code(), password) == "invalid_request"


def test_signing_in_and_out(admin: Browser, browser: Callable[..., Browser]) -> None:
    """The name is not case sensitive, and the session ends on the server too."""
    phone = browser()
    assert phone.sign_in(" Owner ").json()["account"]["username"] == "owner"
    assert phone.send("GET", "/me").status_code == 200
    stolen = phone.http.cookies["slicebook_session"]
    assert phone.send("DELETE", "/session").status_code == 204
    assert "slicebook_session" not in phone.http.cookies
    thief = browser(cookies={"slicebook_session": stolen})
    assert thief.send("GET", "/me").status_code == 401
    assert admin.send("GET", "/me").status_code == 200


def test_someone_knows_whether_they_are_alone(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """What is about other people then stays out of the way."""
    assert admin.send("GET", "/session").json()["alone"] is True
    guest = invite("guest")
    for browser in (admin, guest):
        assert browser.send("GET", "/session").json()["alone"] is False


def test_a_refusal_does_not_tell_which_accounts_exist(
    admin: Browser, browser: Callable[..., Browser], invite: Callable[..., Browser]
) -> None:
    """Unknown name, wrong password and disabled account look the same."""
    invite("former")
    [former] = [u for u in admin.send("GET", "/users").json() if u["username"] == "former"]
    admin.send("PATCH", f"/users/{former['id']}", {"active": False})
    stranger = browser()
    answers = [
        stranger.sign_in("nobody"),
        stranger.sign_in("owner", "wrong password"),
        stranger.sign_in("former"),
    ]
    assert {answer.status_code for answer in answers} == {401}
    assert len({answer.text for answer in answers}) == 1


@pytest.mark.parametrize("username", ["owner", "nobody"])
def test_five_failures_lock_the_name_for_a_while(
    admin: Browser, browser: Callable[..., Browser], username: str
) -> None:
    """Whether the account exists or not. Browsers already signed in are not affected."""
    stranger = browser()
    codes = [stranger.sign_in(username, "wrong password").json()["code"] for _ in range(6)]
    assert codes == ["wrong_credentials"] * 5 + ["too_many_attempts"]
    refused = stranger.sign_in(username)
    assert refused.status_code == 429
    assert 0 < int(refused.headers["retry-after"]) <= 901
    assert admin.send("GET", "/me").status_code == 200


def test_success_forgets_the_failures(admin: Browser, browser: Callable[..., Browser]) -> None:
    """A few typing mistakes a day must never add up."""
    person = browser()
    for _ in range(3):
        for _ in range(4):
            person.sign_in("owner", "wrong password")
        assert person.sign_in("owner").status_code == 200
        limits.anonymous.reset()


def test_guesses_are_limited_whatever_the_name(client: TestClient, admin: Browser) -> None:
    """Trying one password on many names is an attack too."""
    limits.anonymous.reset()
    codes = [
        client.post(
            "/api/v1/session", json={"username": f"name{n}", "password": PASSWORD}
        ).status_code
        for n in range(21)
    ]
    assert codes == [401] * 20 + [429]


def test_the_cookie_is_out_of_reach_of_scripts_and_other_sites(client: TestClient) -> None:
    """Secure only when the browser uses HTTPS, directly or through any proxy."""
    account = {"username": "owner", "password": PASSWORD}
    answer = client.post("/api/v1/setup", json={"code": _setup_code(), **account})
    cookie = answer.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "secure" not in cookie
    https = {"X-Forwarded-Proto": "https"}
    proxied = client.post("/api/v1/session", json=account, headers=https)
    assert "secure" in proxied.headers["set-cookie"].lower()


COOKIE = "slicebook_session"


def _grow_old(browser: Browser, **ages: timedelta) -> None:
    """Move the dates of the session of a browser back."""
    [here] = [one for one in browser.send("GET", "/me/sessions").json() if one["here"]]
    with open_database() as db:
        session = db.get_one(WebSession, uuid.UUID(here["id"]))
        for name, age in ages.items():
            setattr(session, name, getattr(session, name) - age)
        db.commit()


def _state(browser: Browser) -> str:
    return browser.send("GET", "/session").json()["state"]


@pytest.mark.parametrize(
    ("stay", "unused", "whole"),
    [
        (True, timedelta(days=30), timedelta(days=90)),
        (False, timedelta(hours=1), timedelta(days=7)),
    ],
)
def test_a_session_ends_without_use_and_whatever_its_use(
    admin: Browser, browser: Callable[..., Browser], stay: bool, unused: timedelta, whole: timedelta
) -> None:
    """Much later for a browser that someone chose to keep signed in."""
    assert _state(admin) == "signed_in"
    phone, bit = browser(), timedelta(minutes=5)
    cookie = phone.sign_in("owner", stay=stay).headers["set-cookie"].lower()
    assert phone.send("GET", "/session").json()["kept"] == stay
    # Without a duration, the browser forgets it when it closes.
    assert ("max-age=2592000" in cookie) == stay
    assert ("max-age" in cookie) == stay
    for _ in range(2):
        _grow_old(phone, last_used_at=unused - bit)
        assert _state(phone) == "signed_in", "used in between"
    _grow_old(phone, last_used_at=unused + bit)
    assert _state(phone) == "signed_out"
    assert COOKIE not in phone.http.cookies
    phone.sign_in("owner", stay=stay)
    _grow_old(phone, created_at=whole - bit)
    assert _state(phone) == "signed_in"
    _grow_old(phone, created_at=2 * bit)
    assert _state(phone) == "signed_out", "although it was used a moment ago"
    with open_database() as db:
        sessions.purge(db)
        db.commit()
        assert len(db.scalars(select(WebSession)).all()) == 1


def test_the_secret_of_a_browser_that_stays_signed_in_changes(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """Once a day. An answer that was lost or two pages at once sign nobody out."""
    phone, day = browser(), timedelta(days=1, minutes=1)
    phone.sign_in("owner", stay=True)
    first = phone.http.cookies[COOKIE]
    assert "set-cookie" not in phone.send("GET", "/session").headers
    proof = phone.http.headers["X-CSRF-Token"]
    _grow_old(phone, renewed_at=day)
    answer = phone.send("GET", "/session")
    second = phone.http.cookies[COOKIE]
    assert "max-age" in answer.headers["set-cookie"].lower()
    assert first != second
    # The answer was lost on the way: the browser still has the first one, and asks again.
    lost = browser(cookies={COOKIE: first})
    answer = lost.send("GET", "/session")
    assert f"{COOKIE}={second};" in answer.headers["set-cookie"]
    lost = browser(cookies={COOKIE: first})
    # Then it arrives. What was on its way with the first one still works, for a moment.
    assert phone.send("GET", "/me").status_code == 200
    assert lost.send("GET", "/me").status_code == 200
    # The proof of the pages that were open is the same.
    assert phone.send("GET", "/session").json()["csrf_token"] == proof
    # One that ends with the browser keeps its secret.
    computer = browser()
    computer.sign_in("owner")
    _grow_old(computer, renewed_at=day)
    assert "set-cookie" not in computer.send("GET", "/session").headers
    assert _state(admin) == "signed_in"


def test_a_copied_cookie_shows_itself(admin: Browser, browser: Callable[..., Browser]) -> None:
    """Whoever comes second with it closes the session for both, and the log says so."""
    phone = browser()
    phone.sign_in("owner", stay=True)
    thief = browser(cookies={COOKIE: phone.http.cookies[COOKIE]})
    assert _state(thief) == "signed_in"
    _grow_old(phone, renewed_at=timedelta(days=2))
    phone.send("GET", "/session")
    phone.send("GET", "/me")
    _grow_old(phone, replaced_at=timedelta(minutes=3))
    assert thief.send("GET", "/me").status_code == 401
    assert phone.send("GET", "/me").status_code == 401
    assert _state(admin) == "signed_in"
    [last, *_] = admin.send("GET", "/activity").json()
    assert (last["action"], last["actor"]) == ("session_copied", "owner")


def test_a_copied_cookie_does_not_take_the_next_key_for_itself(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """It asks first, every day, and throws the answer away: the browser would never get one."""
    phone = browser()
    phone.sign_in("owner", stay=True)
    first = phone.http.cookies[COOKIE]
    _grow_old(phone, renewed_at=timedelta(days=1, minutes=1))
    assert "set-cookie" in browser(cookies={COOKIE: first}).send("GET", "/session").headers
    # The browser comes hours later, and gets the same one.
    assert "set-cookie" in phone.send("GET", "/session").headers
    assert phone.http.cookies[COOKIE] != first
    assert phone.send("GET", "/me").status_code == 200
    _grow_old(phone, replaced_at=timedelta(minutes=3))
    assert browser(cookies={COOKIE: first}).send("GET", "/me").status_code == 401
    [last, *_] = admin.send("GET", "/activity").json()
    assert last["action"] == "session_copied"


def test_one_sees_and_closes_ones_browsers(
    admin: Browser, browser: Callable[..., Browser], invite: Callable[..., Browser]
) -> None:
    """Those of the account alone, with dates and nothing else."""
    phone, guest = browser(), invite("guest")
    phone.sign_in("owner", stay=True)
    listed = admin.send("GET", "/me/sessions").json()
    assert [(one["here"], one["kept"]) for one in listed] == [(False, True), (True, False)]
    assert set(listed[0]) == {"id", "here", "opened_at", "last_used_at", "kept"}
    assert admin.send("GET", "/me/export").json()["sessions"] == listed
    path = f"/me/sessions/{listed[0]['id']}"
    assert guest.send("DELETE", path).status_code == 404
    assert _state(phone) == "signed_in"
    assert admin.send("DELETE", path).status_code == 204
    assert _state(phone) == "signed_out"
    assert admin.send("DELETE", path).status_code == 404


def test_the_password_is_asked_again_before_giving_access(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """A browser that was left open must not make a token, nor touch an account."""
    invite("guest")
    [guest] = [one for one in admin.send("GET", "/users").json() if one["username"] == "guest"]
    asks = [
        ("POST", "/me/tokens", {"name": "Backup", "scope": "read", "days": 1}),
        ("POST", "/links", {"role": "admin"}),
        ("PATCH", f"/users/{guest['id']}", {"role": "admin"}),
        ("DELETE", f"/users/{guest['id']}/two-step", None),
        ("DELETE", f"/users/{guest['id']}", None),
    ]
    _grow_old(admin, confirmed_at=timedelta(minutes=16))
    for method, path, body in asks:
        answer = admin.send(method, path, body)
        assert (answer.status_code, answer.json()["code"]) == (403, "confirm_password"), path
    # The rest goes on.
    assert admin.send("POST", "/projects", {"title": "Lamp"}).status_code == 201
    wrong = admin.send("POST", "/me/confirm", {"password": "not this one"})
    assert wrong.json()["code"] == "wrong_password"
    assert admin.send("POST", "/me/confirm", {"password": PASSWORD}).status_code == 204
    for method, path, body in asks:
        assert admin.send(method, path, body).status_code < 300, path


def test_a_copy_of_the_database_does_not_open_a_session(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """Only a fingerprint is stored, and it depends on a key kept in another file."""
    with open_database() as db:
        stored = db.scalars(select(WebSession.fingerprint)).one()
    assert stored != admin.http.cookies["slicebook_session"]
    thief = browser(cookies={"slicebook_session": stored})
    assert thief.send("GET", "/me").status_code == 401
