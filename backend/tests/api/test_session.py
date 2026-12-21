"""First account, signing in and out."""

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


@pytest.mark.parametrize("password", ["short", "x" * 11, "x" * 257])
def test_a_password_has_a_length_and_no_other_rule(
    browser: Callable[..., Browser], password: str
) -> None:
    """Twelve characters at least, and a limit so that hashing stays cheap."""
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


def test_an_unused_session_ends(admin: Browser) -> None:
    """Thirty days without use, and the browser has to sign in again."""

    def grow_old(days: int) -> None:
        with open_database() as db:
            db.scalars(select(WebSession)).one().last_used_at -= timedelta(days=days)
            db.commit()

    grow_old(29)
    assert admin.send("GET", "/session").json()["state"] == "signed_in"
    grow_old(29)
    assert admin.send("GET", "/session").json()["state"] == "signed_in", "used in between"
    grow_old(31)
    assert admin.send("GET", "/session").json()["state"] == "signed_out"
    assert "slicebook_session" not in admin.http.cookies


def test_a_copy_of_the_database_does_not_open_a_session(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """Only a fingerprint is stored, and it depends on a key kept in another file."""
    with open_database() as db:
        stored = db.scalars(select(WebSession.fingerprint)).one()
    assert stored != admin.http.cookies["slicebook_session"]
    thief = browser(cookies={"slicebook_session": stored})
    assert thief.send("GET", "/me").status_code == 401
