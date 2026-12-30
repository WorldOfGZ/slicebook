"""Access that was withdrawn stays withdrawn: it is not kept, brought back, nor taken in advance."""

import errno
import os
import sqlite3
import tarfile
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from conftest import PASSWORD, Browser
from library import CUBE, add_version, allow_sharing, new_project, reload, upload
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from slicebook.api import sending
from slicebook.api.access import COOKIE
from slicebook.core import crypto, limits
from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import (
    AccountLink,
    ApiToken,
    AuditEntry,
    Role,
    Scope,
    Setting,
    TrashEntry,
    User,
    WebSession,
)
from slicebook.models.base import utc_now
from slicebook.services import (
    archives,
    backups,
    guard,
    passwords,
    realign,
    sessions,
    setup,
    trash,
    two_step,
)
from slicebook.storage import library, locks

NEW_PASSWORD = "another long password"
type Browsers = Callable[..., Browser]


def _token(owner: Browser, browser: Browsers, **fields: object) -> Browser:
    answer = owner.send("POST", "/me/tokens", {"name": "script", **fields})
    assert answer.status_code == 201, answer.text
    return browser(headers={"Authorization": f"Bearer {answer.json()['secret']}"})


def _id(person: Browser) -> str:
    return person.send("GET", "/me").json()["id"]


def _secret(path: str) -> str:
    return path.partition("#")[2]


def _change(person: Browser, old: str = PASSWORD, new: str = NEW_PASSWORD) -> int:
    body = {"current_password": old, "new_password": new}
    return person.send("POST", "/me/password", body).status_code


def _copy(person: Browser, browser: Browsers) -> Browser:
    """Someone with the cookie of a browser."""
    return browser(
        cookies={COOKIE: person.http.cookies[COOKIE]},
        headers={"X-CSRF-Token": person.http.headers["X-CSRF-Token"]},
    )


def _code(answer: Any) -> tuple[int, str]:
    return answer.status_code, answer.json()["code"]


# Keys that were copied, and links that are on their way


def test_a_copied_cookie_ends_with_the_password(admin: Browser, browser: Browsers) -> None:
    """Also when the password is changed in the very browser that was copied."""
    phone = browser()
    phone.sign_in("owner", stay=True)
    thief = _copy(phone, browser)
    assert thief.send("GET", "/me").status_code == 200
    assert _change(phone) == 204
    assert thief.send("GET", "/me").status_code == 401
    assert phone.send("GET", "/me").status_code == 200
    # The pages that are open go on, and the browser still stays signed in.
    assert phone.send("POST", "/projects", {"title": "Lamp"}).status_code == 201
    assert phone.send("GET", "/session").json()["kept"]
    assert admin.send("GET", "/me").status_code == 401


def test_a_copied_cookie_ends_when_one_signs_out_elsewhere(
    admin: Browser, browser: Browsers
) -> None:
    """The list shows one browser for both."""
    thief = _copy(admin, browser)
    assert admin.send("DELETE", "/me/other-sessions").status_code == 204
    assert thief.send("GET", "/me").status_code == 401
    assert admin.send("GET", "/me").status_code == 200


def test_a_key_on_its_way_ends_with_the_password(admin: Browser, browser: Browsers) -> None:
    """A copy may hold the next one, and wait."""
    phone = browser()
    phone.sign_in("owner", stay=True)
    thief = _copy(phone, browser)
    with open_database() as db:
        db.execute(update(WebSession).values(renewed_at=utc_now() - timedelta(days=2)))
        db.commit()
    answer = thief.send("GET", "/session")
    following = answer.headers["set-cookie"].partition("=")[2].partition(";")[0]
    assert _change(phone) == 204
    assert browser(cookies={COOKIE: following}).send("GET", "/me").status_code == 401
    assert phone.send("GET", "/me").status_code == 200


def test_a_key_that_is_withdrawn_as_it_is_taken_up(
    admin: Browser, browser: Browsers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The browser comes with its next key while the others are signed out."""
    phone = browser()
    phone.sign_in("owner", stay=True)
    with open_database() as db:
        db.execute(update(WebSession).values(renewed_at=utc_now() - timedelta(days=2)))
        db.commit()
    # The answer holds the next key, which the next request takes up.
    assert phone.send("GET", "/session").status_code == 200
    real = sessions._take_up

    def late(db: Session, session: WebSession, given: str) -> bool:
        with open_database() as other:
            other.execute(delete(WebSession).where(WebSession.id == session.id))
            other.commit()
        return real(db, session, given)

    with monkeypatch.context() as slow:
        slow.setattr(sessions, "_take_up", late)
        assert phone.send("GET", "/me").status_code == 401
    assert admin.send("GET", "/me").status_code == 200


def test_a_password_link_ends_with_the_password(admin: Browser, invite: Browsers) -> None:
    """Someone else may have read it, and would take the account back from its owner."""
    guest = invite("guest")
    path = admin.send("POST", "/links", {"user_id": _id(guest)}).json()["path"]
    assert _change(guest) == 204
    body = {"secret": _secret(path), "password": "the password of a thief"}
    assert _code(guest.send("POST", "/links/password", body)) == (404, "link_unknown")
    # The same for an account that is disabled: the password would count once it is back.
    path = admin.send("POST", "/links", {"user_id": _id(guest)}).json()["path"]
    admin.send("PATCH", f"/users/{_id(guest)}", {"active": False})
    body["secret"] = _secret(path)
    assert _code(guest.send("POST", "/links/password", body)) == (404, "link_unknown")
    assert admin.send("GET", "/links").json() == []


# What a token or a browser left open must not do


def test_a_token_lets_nobody_in_a_project(
    admin: Browser, invite: Browsers, browser: Browsers
) -> None:
    """The person would stay once the token is revoked. A browser left open does it no more."""
    invite("guest")
    project = new_project(admin)
    path = f"/projects/{project['id']}/members"
    member = {"username": "guest", "role": "owner"}
    for fields in ({"scope": "write"}, {"scope": "write", "project_id": project["id"]}):
        script = _token(admin, browser, **fields)
        assert _code(script.send("PUT", path, member)) == (403, "forbidden")
    with open_database() as db:
        db.execute(update(WebSession).values(confirmed_at=utc_now() - timedelta(minutes=16)))
        db.commit()
    assert _code(admin.send("PUT", path, member)) == (403, "confirm_password")
    assert admin.send("POST", "/me/confirm", {"password": PASSWORD}).status_code == 204
    assert admin.send("PUT", path, member).status_code == 200


@pytest.mark.parametrize(
    "changed", [{"public_address": "https://evil.example"}, {"trusted_proxies": ["0.0.0.0/0"]}]
)
def test_a_token_does_not_choose_where_links_lead(
    admin: Browser, browser: Browsers, changed: dict[str, Any]
) -> None:
    """The command for a new password starts its link with the public address."""
    script = _token(admin, browser, scope="admin")
    settings = script.send("GET", "/settings").json()["settings"]
    assert _code(script.send("PUT", "/settings", settings | changed)) == (403, "forbidden")
    # The rest is what an administration token is for.
    assert script.send("PUT", "/settings", settings | {"trash_days": 5}).status_code == 200
    assert admin.send("PUT", "/settings", settings | changed).status_code == 200
    with open_database() as db:
        db.execute(update(WebSession).values(confirmed_at=utc_now() - timedelta(minutes=16)))
        db.commit()
    assert _code(admin.send("PUT", "/settings", settings)) == (403, "confirm_password")


def test_a_member_does_not_prepare_the_token_of_an_administrator(
    admin: Browser, invite: Browsers, browser: Browsers
) -> None:
    """It would run the instance the day the account does, and nobody would know."""
    guest = invite("guest")
    body = {"name": "later", "scope": "admin"}
    assert _code(guest.send("POST", "/me/tokens", body)) == (403, "forbidden")
    # One that was made by an earlier version.
    script = _token(guest, browser, scope="write")
    with open_database() as db:
        db.execute(update(ApiToken).values(scope=Scope.ADMIN))
        db.commit()
    assert admin.send("PATCH", f"/users/{_id(guest)}", {"role": "admin"}).status_code == 200
    assert _code(script.send("GET", "/settings")) == (403, "forbidden")
    assert guest.send("GET", "/settings").status_code == 200
    assert _token(guest, browser, scope="admin").send("GET", "/settings").status_code == 200


def test_another_name_is_not_another_chance(admin: Browser, browser: Browsers) -> None:
    """A browser left open could change the name, and guess the password without a limit."""
    stranger = browser()
    for _ in range(5):
        stranger.sign_in("owner", "wrong")
    assert _code(stranger.sign_in("owner")) == (429, "too_many_attempts")
    assert admin.send("PATCH", "/me", {"username": "boss"}).status_code == 200
    assert _code(stranger.sign_in("boss")) == (429, "too_many_attempts")


def test_a_new_name_leaves_a_trace(admin: Browser, invite: Browsers) -> None:
    """The log shows the names of today: the one before would be lost."""
    guest = invite("guest")
    assert guest.send("PATCH", "/me", {"username": "guest"}).status_code == 200
    assert guest.send("PATCH", "/me", {"username": "visitor"}).status_code == 200
    first, second, *_ = admin.send("GET", "/activity").json()
    assert (first["action"], first["actor"], first["detail"]) == (
        "username_changed",
        "visitor",
        "guest",
    )
    assert second["action"] != "username_changed"
    with open_database() as db:
        db.execute(update(WebSession).values(confirmed_at=utc_now() - timedelta(minutes=16)))
        db.commit()
    answer = guest.send("PATCH", "/me", {"username": "guest"})
    assert _code(answer) == (403, "confirm_password")


def test_a_deleted_account_leaves_no_picture_in_the_browser(invite: Browsers) -> None:
    """Someone else may use this browser next. The same as signing out."""
    answer = invite("guest").send("POST", "/me/delete", {"password": PASSWORD})
    assert answer.headers["clear-site-data"] == '"cache"'
    assert f'{COOKIE}=""' in answer.headers["set-cookie"]


# Guessing


def test_invented_names_do_not_free_the_one_that_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    """The memory is limited, and the oldest name was forgotten first."""
    monkeypatch.setattr(limits, "_MAX_KEYS", 50)
    limiter = limits.Limiter(2, 60)
    for _ in range(2):
        limiter.take("owner")
    for number in range(500):
        limiter.take(f"invented {number}")
    with pytest.raises(AppError):
        limiter.take("owner")
    assert len(limiter._uses) <= 50


def test_the_password_of_a_link_is_not_guessed_from_everywhere(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Someone with thousands of addresses has as many times five tries."""
    allow_sharing()
    project = new_project(admin)
    add_version(admin, project)
    link = admin.send("POST", f"/projects/{project['id']}/shares", {"password": "s3cret"}).json()
    other = admin.send("POST", f"/projects/{project['id']}/shares", {"password": "s3cret"}).json()
    monkeypatch.setattr(limits.links, "_limit", 3)
    numbers = iter(range(1000))
    monkeypatch.setattr(limits, "address_key", lambda _address: str(next(numbers)))

    def unlock(path: str, password: str) -> int:
        return admin.http.post(f"{path}/unlock", json={"password": password}).status_code

    assert [unlock(link["path"], "wrong") for _ in range(4)] == [403, 403, 403, 429]
    assert unlock(link["path"], "s3cret") == 429
    assert unlock(other["path"], "s3cret") == 200


# What was read before, and is not true any more


@contextmanager
def _meanwhile(monkeypatch: pytest.MonkeyPatch, act: Callable[[], object]) -> Iterator[None]:
    """Do something just after a password was checked, as another request could."""
    check, done = passwords.matches, False

    def matches(password: str, hashed: str | None) -> bool:
        nonlocal done
        right = check(password, hashed)
        if not done:
            done = True
            act()
        return right

    with monkeypatch.context() as patched:
        patched.setattr(passwords, "matches", matches)
        yield
    assert done


def test_a_sign_in_under_way_ends_with_the_password(
    admin: Browser, browser: Browsers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The old password was right when it was checked, a moment before every session was closed."""
    thief = browser()
    with _meanwhile(monkeypatch, lambda: _change(admin)):
        assert _code(thief.sign_in("owner", stay=True)) == (401, "wrong_credentials")
    assert thief.send("GET", "/me").status_code == 401
    assert admin.send("GET", "/me").status_code == 200


def test_a_sign_in_under_way_of_an_account_that_goes(
    admin: Browser, invite: Browsers, browser: Browsers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Disabled, or deleted."""
    guest = invite("guest")
    path = f"/users/{_id(guest)}"
    for method, body in (("PATCH", {"active": False}), ("DELETE", None)):
        admin.send("PATCH", path, {"active": True})
        with _meanwhile(monkeypatch, lambda: admin.send(method, path, body)):  # noqa: B023
            assert _code(browser().sign_in("guest")) == (401, "wrong_credentials")


def test_a_password_change_under_way_does_not_undo_another(
    admin: Browser, invite: Browsers, browser: Browsers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An intruder who keeps asking would take the account back from who has just reset it."""
    guest = invite("guest")
    thief = browser()
    thief.sign_in("guest")
    link = _secret(admin.send("POST", "/links", {"user_id": _id(guest)}).json()["path"])
    reset = {"secret": link, "password": NEW_PASSWORD}

    def take_back() -> None:
        assert guest.send("POST", "/links/password", reset).status_code == 204

    with _meanwhile(monkeypatch, take_back):
        assert _change(thief, PASSWORD, PASSWORD) == 403
    assert browser().sign_in("guest").status_code == 401
    assert browser().sign_in("guest", NEW_PASSWORD).status_code == 200


def test_what_takes_the_password_takes_the_one_of_now(
    admin: Browser, invite: Browsers, browser: Browsers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deleting the account, two-step sign-in, and saying again who one is."""
    guest = invite("guest")
    old = PASSWORD
    for number, path in enumerate(("/me/delete", "/me/two-step/off", "/me/confirm")):
        thief, new = browser(), f"password number {number}"
        assert thief.sign_in("guest", old).status_code == 200
        with _meanwhile(monkeypatch, lambda: _change(guest, old, new)):  # noqa: B023
            answer = thief.send("POST", path, {"password": old})
        assert _code(answer) == (403, "wrong_password"), path
        old = new
    assert guest.send("GET", "/me").status_code == 200


@pytest.mark.parametrize("recovery", [True, False])
def test_a_code_serves_once_even_at_the_same_time(
    admin: Browser, browser: Browsers, monkeypatch: pytest.MonkeyPatch, recovery: bool
) -> None:
    """Someone who saw it types it while its owner does."""
    monkeypatch.setattr(two_step.time, "time", lambda: 1_800_000_000.0)
    secret = admin.send("POST", "/me/two-step/secret").json()["secret"]
    step = 1_800_000_000 // 30
    body = {"secret": secret, "code": two_step.code_at(secret, step - 1), "password": PASSWORD}
    phone = browser()
    assert phone.sign_in("owner").status_code == 200
    codes = admin.send("POST", "/me/two-step", body).json()["recovery_codes"]
    # Whoever got in without a code is out.
    assert phone.send("GET", "/me").status_code == 401
    assert admin.send("GET", "/me").json()["two_step"]
    code = codes[0] if recovery else two_step.code_at(secret, step)

    def owner_first() -> None:
        assert phone.sign_in("owner", code=code).status_code == 200

    thief = browser()
    with _meanwhile(monkeypatch, owner_first):
        assert _code(thief.sign_in("owner", code=code)) == (401, "wrong_code")
    assert phone.send("GET", "/me").status_code == 200


def test_new_recovery_codes_replace_the_old_ones(
    admin: Browser, browser: Browsers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A sign-in with an old one, at the same time, must not put them back."""
    monkeypatch.setattr(two_step.time, "time", lambda: 1_800_000_000.0)

    def turn_on() -> list[str]:
        secret = admin.send("POST", "/me/two-step/secret").json()["secret"]
        code = two_step.code_at(secret, 1_800_000_000 // 30)
        body = {"secret": secret, "code": code, "password": PASSWORD}
        return admin.send("POST", "/me/two-step", body).json()["recovery_codes"]

    old, new = turn_on(), []
    with _meanwhile(monkeypatch, lambda: new.extend(turn_on())):
        assert _code(browser().sign_in("owner", code=old[0])) == (401, "wrong_code")
    assert browser().sign_in("owner", code=old[1]).status_code == 401
    assert browser().sign_in("owner", code=new[0]).status_code == 200


def test_an_invitation_serves_once_even_at_the_same_time(
    admin: Browser, browser: Browsers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Making the hash of a password leaves the time to ask twice, or to withdraw the link."""
    make, done = passwords.hash_password, False
    path = admin.send("POST", "/links", {"role": "admin"}).json()["path"]

    def join(name: str) -> Any:
        body = {"secret": _secret(path), "username": name, "password": PASSWORD}
        return browser().send("POST", "/links/join", body)

    def hash_password(password: str) -> str:
        nonlocal done
        if not done:
            done = True
            assert join("first").status_code == 201
        return make(password)

    monkeypatch.setattr(passwords, "hash_password", hash_password)
    assert _code(join("second")) == (404, "link_unknown")
    assert [one["username"] for one in admin.send("GET", "/users").json()] == ["first", "owner"]


def test_two_owners_do_not_come_with_the_same_code(
    browser: Browsers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first account is the first one, even when two people ask at the same time."""
    make, done = passwords.hash_password, False
    code = get_settings().setup_code_path.read_text(encoding="ascii")

    def set_up(name: str) -> Any:
        body = {"code": code, "username": name, "password": PASSWORD}
        return browser().send("POST", "/setup", body)

    def hash_password(password: str) -> str:
        nonlocal done
        if not done:
            done = True
            assert set_up("first").status_code == 201
        return make(password)

    monkeypatch.setattr(passwords, "hash_password", hash_password)
    assert _code(set_up("second")) == (409, "already_set_up")


def test_an_empty_setup_code_opens_nothing(browser: Browsers) -> None:
    """A stop at the wrong moment could leave an empty file, and anyone can type that."""
    path = get_settings().setup_code_path
    path.write_text("", encoding="ascii")
    body = {"code": " - ", "username": "thief", "password": PASSWORD}
    assert _code(browser().send("POST", "/setup", body)) == (403, "wrong_setup_code")
    code = path.read_text(encoding="ascii")
    assert len(code) == 14
    assert setup.setup_code() == code
    assert browser().send("POST", "/setup", body | {"code": code}).status_code == 201


def test_a_full_disk_leaves_no_empty_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """The next start would take it for the key."""
    path = get_settings().key_path
    path.unlink(missing_ok=True)
    crypto._key.cache_clear()

    @contextmanager
    def full(descriptor: int, _mode: str) -> Iterator[None]:
        os.close(descriptor)
        raise OSError(errno.ENOSPC, "No space left on device")
        yield

    with monkeypatch.context() as disk:
        disk.setattr(os, "fdopen", full)
        with pytest.raises(OSError, match="No space"):
            crypto.fingerprint("test", "secret")
    assert not path.exists()
    assert crypto.fingerprint("test", "secret")
    assert len(path.read_bytes()) == 44


def test_an_empty_key_protects_nothing() -> None:
    """The same for the key of the instance."""
    path = get_settings().key_path
    crypto._key.cache_clear()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    crypto.fingerprint("session", "a")
    assert len(path.read_bytes()) == 44
    crypto._key.cache_clear()


# An administrator, or the owner of a project, who is sent away


@contextmanager
def _in_the_queue(key: UUID, act: Callable[[], object]) -> Iterator[None]:
    """Do something while the next request waits for its turn."""
    held, waiting = locks.held, True

    @contextmanager
    def slow(wanted: UUID) -> Iterator[None]:
        nonlocal waiting
        if wanted == key and waiting:
            waiting = False
            act()
        with held(wanted):
            yield

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(locks, "held", slow)
        yield
    assert not waiting


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PATCH", "/users/{me}", {"role": "admin", "active": True}),
        ("POST", "/links", {"role": "admin"}),
        ("POST", "/links", {"user_id": "{me}"}),
        ("DELETE", "/users/{owner}", None),
        ("DELETE", "/users/{owner}/two-step", None),
        ("POST", "/users/{owner}/export", None),
    ],
)
def test_an_administrator_who_was_sent_away_does_not_come_back(
    admin: Browser, invite: Browsers, method: str, path: str, body: Any
) -> None:
    """With a request that was accepted before, and waited for its turn."""
    boss = invite("boss", "admin")
    ids = {"me": _id(boss), "owner": _id(admin)}
    if body and "user_id" in body:
        body = {"user_id": ids["me"]}

    def send_away() -> None:
        answer = admin.send("PATCH", f"/users/{ids['me']}", {"role": "member"})
        assert answer.status_code == 200

    with _in_the_queue(locks.ACCOUNTS, send_away):
        assert _code(boss.send(method, path.format(**ids), body)) == (403, "forbidden")
    assert boss.send("GET", "/me").json()["role"] == "member"
    assert admin.send("GET", "/links").json() == []


def test_an_owner_who_was_taken_out_does_not_come_back(admin: Browser, invite: Browsers) -> None:
    """Nor changes anything: their role is read again once it is their turn."""
    guest = invite("guest")
    project = new_project(admin)
    root = f"/projects/{project['id']}"
    member = {"username": "guest", "role": "owner"}

    def take_out() -> None:
        assert admin.send("DELETE", f"{root}/members/{_id(guest)}").status_code == 204

    for method, path, body in (
        ("PUT", "/members", member),
        ("PATCH", "", {"title": "Mine"}),
        ("POST", "/notes", {"title": "Still", "content": "here"}),
        ("DELETE", "", None),
    ):
        assert admin.send("PUT", f"{root}/members", member).status_code == 200
        with _in_the_queue(UUID(project["id"]), take_out):
            answer = guest.send(method, f"{root}{path}", body)
        assert _code(answer) == (404, "not_found"), path
    found = reload(admin, project)
    assert (found["title"], found["notes"], len(found["members"])) == ("Desk lamp", [], 1)


def test_an_owner_who_only_views_now(admin: Browser, invite: Browsers) -> None:
    """The one who removes people is asked again too, and anyone can still leave."""
    guest, project = invite("guest"), new_project(admin)
    path = f"/projects/{project['id']}/members"
    admin.send("PUT", path, {"username": "guest", "role": "owner"})

    def lower() -> None:
        answer = admin.send("PUT", path, {"username": "guest", "role": "viewer"})
        assert answer.status_code == 200

    with _in_the_queue(UUID(project["id"]), lower):
        answer = guest.send("DELETE", f"{path}/{_id(admin)}")
    assert _code(answer) == (403, "forbidden")
    assert guest.send("DELETE", f"{path}/{_id(guest)}").status_code == 204


def test_a_file_that_was_on_its_way(
    admin: Browser, invite: Browsers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The copy to the library can take minutes, during which someone is taken out."""
    guest, project = invite("guest"), new_project(admin)
    root = f"/projects/{project['id']}"
    admin.send("PUT", f"{root}/members", {"username": "guest", "role": "editor"})
    sent = upload(guest, project, CUBE)
    parcel = library.parcel

    @contextmanager
    def slow(*arguments: Any) -> Iterator[library.Parcel]:
        with parcel(*arguments) as copied:
            admin.send("DELETE", f"{root}/members/{_id(guest)}")
            yield copied

    monkeypatch.setattr(library, "parcel", slow)
    answer = guest.send("POST", f"{root}/files", {"upload_id": sent, "name": "cube.stl"})
    assert _code(answer) == (404, "not_found")
    assert reload(admin, project)["files"] == []


@pytest.mark.parametrize("limited", [True, False])
def test_a_slicer_whose_token_was_revoked(admin: Browser, browser: Browsers, limited: bool) -> None:
    """It may keep a file on its way for as long as it wants."""
    project = new_project(admin)
    fields = {"project_id": project["id"]} if limited else {}
    created = admin.send("POST", "/me/tokens", {"name": "slicer", "scope": "send", **fields})
    token = created.json()
    form = (
        b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.stl"\r\n\r\n'
        + CUBE
        + b"\r\n--x--\r\n"
    )

    receive = sending._receive

    async def slow(*arguments: Any) -> str:
        name = await receive(*arguments)
        done = threading.Thread(
            target=lambda: admin.send("DELETE", f"/me/tokens/{token['token']['id']}")
        )
        done.start()
        done.join()
        return name

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr("slicebook.api.sending._receive", slow)
        answer = browser().http.post(
            "/s/send/api/files/local",
            content=form,
            headers={
                "X-Api-Key": token["secret"],
                "Content-Type": "multipart/form-data; boundary=x",
            },
        )
    assert answer.status_code == 401
    assert reload(admin, project)["files"] == []
    assert admin.send("GET", "/waiting").json() == []


def test_what_is_in_the_trash_asks_again(admin: Browser, invite: Browsers) -> None:
    """Bringing something back or erasing it waits for its turn as well."""
    guest, project = invite("guest"), new_project(admin)
    root = f"/projects/{project['id']}"
    admin.send("PUT", f"{root}/members", {"username": "guest", "role": "editor"})
    admin.send("POST", f"{root}/notes", {"title": "Glue", "content": "Epoxy"})
    note = reload(admin, project)["notes"][0]["id"]
    admin.send("DELETE", f"{root}/notes/{note}")
    [entry] = guest.send("GET", "/trash").json()

    def take_out() -> None:
        assert admin.send("DELETE", f"{root}/members/{_id(guest)}").status_code == 204

    for method, path in (
        ("POST", f"/trash/{entry['id']}/restore"),
        ("DELETE", f"/trash/{entry['id']}"),
    ):
        admin.send("PUT", f"{root}/members", {"username": "guest", "role": "editor"})
        with _in_the_queue(UUID(project["id"]), take_out):
            assert _code(guest.send(method, path)) == (404, "not_found")
    assert len(admin.send("GET", "/trash").json()) == 1


# What was interrupted, or put back


def test_a_deletion_that_ends_later_knows_who_left(
    admin: Browser, invite: Browsers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The project could be used until then: it keeps what was added, and who was in it last."""
    guest, project = invite("guest"), new_project(admin)
    root = f"/projects/{project['id']}"
    admin.send("PUT", f"{root}/members", {"username": "guest", "role": "owner"})
    add_version(admin, project)

    def stop(*_arguments: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patched, pytest.raises(KeyboardInterrupt), open_database() as db:
        patched.setattr(trash, "_move_in", stop)
        owner = db.scalars(select(User).where(User.username == "owner")).one()
        found = trash.Project
        trash.put_project(db, db.get_one(found, UUID(project["id"])), owner)
    assert guest.send("GET", "/trash").json() == []
    assert admin.send("DELETE", f"{root}/members/{_id(guest)}").status_code == 204
    admin.send("POST", f"{root}/notes", {"title": "Late", "content": "but there"})
    add_version(admin, project, name="late.stl")
    with open_database() as db:
        trash.purge(db)
        entry = db.scalars(select(TrashEntry)).one()
        assert (entry.moving, entry.size) == (False, 2 * len(CUBE))
    assert guest.send("GET", "/trash").json() == []
    [entry] = admin.send("GET", "/trash").json()
    assert _code(guest.send("POST", f"/trash/{entry['id']}/restore")) == (404, "not_found")
    assert admin.send("POST", f"/trash/{entry['id']}/restore").status_code == 200
    back = reload(admin, project)
    assert [one["title"] for one in back["notes"]] == ["Late"]
    assert sorted(one["name"] for one in back["files"]) == ["bracket.stl", "late.stl"]
    assert [one["username"] for one in back["members"]] == ["owner"]


def test_a_project_whose_folder_refuses_stays_whole(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The description goes first: when the disk refuses, no file has moved."""
    project = new_project(admin)
    add_version(admin, project)
    delete = library.delete

    def refuse(*parts: str) -> None:
        if parts[-1] == library.MANIFEST:
            raise AppError(ErrorCode.LIBRARY_UNAVAILABLE, "no", 503)
        delete(*parts)

    with monkeypatch.context() as patched:
        patched.setattr(library, "delete", refuse)
        answer = admin.send("DELETE", f"/projects/{project['id']}")
    assert answer.status_code == 503
    assert admin.send("GET", "/trash").json() == []
    file = reload(admin, project)["files"][0]["id"]
    path = f"/projects/{project['id']}/files/{file}/versions/1/content"
    assert admin.send_raw(path).content == CUBE


def test_a_copy_of_the_database_holds_no_way_in(admin: Browser) -> None:
    """Nor does the one of an update. Put back, it would open to who was sent away since."""
    admin.send("POST", "/links", {"role": "admin"})
    assert admin.send("POST", "/backups").status_code == 201
    [name] = [one.name for one in backups.known()]
    target = get_settings().data_dir / "elsewhere"
    with tarfile.open(backups.folder() / name) as archive:
        archive.extractall(target, filter="data")
    copy = sqlite3.connect(target / "slicebook.db")
    counts = [
        copy.execute(f"SELECT count(*) FROM {table}").fetchone()[0]  # noqa: S608
        for table in ("sessions", "account_links", "users")
    ]
    copy.close()
    assert counts == [0, 0, 1]
    assert admin.send("GET", "/me").status_code == 200


def test_an_older_copy_signs_everyone_out_once(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Copies of earlier versions hold the browsers of that day. The library may be away."""
    admin.send("POST", "/links", {"role": "admin"})

    def away() -> None:
        raise AppError(ErrorCode.LIBRARY_UNAVAILABLE, "no", 503)

    monkeypatch.setattr(library, "check_present", away)
    with open_database() as db:
        db.add(Setting(id=uuid4(), key=backups.PUT_BACK, value=True))
        db.commit()
        realign.run(db)
        assert db.scalars(select(WebSession)).all() == []
        assert db.scalars(select(AccountLink)).all() == []
    assert admin.send("GET", "/me").status_code == 401
    admin.http.cookies.clear()
    assert admin.sign_in("owner").status_code == 200
    with open_database() as db:
        # The next start, while the library is still away.
        realign.run(db)
    assert admin.send("GET", "/me").status_code == 200


def test_an_archive_only_gives_what_was_allowed(admin: Browser) -> None:
    """The next file may be read hours later. Another one could have its name by then."""
    root = get_settings().library_dir
    first, second = root / "first.txt", root / "second.txt"
    root.mkdir(exist_ok=True)
    first.write_bytes(b"1")
    second.write_bytes(b"2")
    pieces = archives.stream([("first.txt", first), ("second.txt", second)])
    second.unlink()
    second.write_bytes(b"added since")
    with pytest.raises(AppError):
        b"".join(pieces)


def test_nothing_is_locked_for_good(admin: Browser) -> None:
    """A refusal lets the next one in."""
    with open_database() as db, pytest.raises(AppError), guard.by_admin(db, User(id=uuid4())):
        pass
    with open_database() as db, guard.by_admin(db, None):
        assert db.scalars(select(User.role)).all() == [Role.ADMIN]
        assert db.scalars(select(AuditEntry)).first() is not None
