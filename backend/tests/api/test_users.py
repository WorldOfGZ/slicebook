"""Accounts and links, seen by an administrator."""

from collections.abc import Callable
from datetime import timedelta

from conftest import PASSWORD, Browser
from sqlalchemy import select

from slicebook.core.database import open_database
from slicebook.models import AccountLink
from slicebook.models.base import utc_now

NEW_PASSWORD = "another long password"


def _id(admin: Browser, username: str) -> str:
    [found] = [u for u in admin.send("GET", "/users").json() if u["username"] == username]
    return found["id"]


def _secret(admin: Browser, **body: str) -> str:
    return admin.send("POST", "/links", body).json()["path"].partition("#")[2]


def test_an_invitation_works_once(admin: Browser, browser: Callable[..., Browser]) -> None:
    """Whoever gets it chooses a name and a password, and has the role that was chosen."""
    path = admin.send("POST", "/links", {"role": "viewer"}).json()["path"]
    page, _, secret = path.partition("#")
    assert page == "/join"
    guest = browser()
    info = guest.send("POST", "/links/read", {"secret": secret}).json()
    assert info == {"purpose": "invite", "username": None, "contact": "", "audit_days": 90}
    body = {"secret": secret, "username": "Guest", "password": PASSWORD}
    joined = guest.send("POST", "/links/join", body)
    assert joined.json()["account"]["role"] == "viewer"
    assert guest.send("GET", "/me").json()["username"] == "guest"
    assert browser().send("POST", "/links/join", body).json()["code"] == "link_unknown"
    assert admin.send("GET", "/links").json() == []


def test_an_invitation_says_who_invites_and_what_is_kept(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """Before there is any account. Every account can read it again afterwards."""
    settings = admin.send("GET", "/settings").json()["settings"]
    body = {**settings, "contact": "Kim, kim@example.com", "audit_days": 12}
    assert admin.send("PUT", "/settings", body).status_code == 200
    guest, secret = browser(), _secret(admin, role="member")
    info = guest.send("POST", "/links/read", {"secret": secret}).json()
    assert (info["contact"], info["audit_days"]) == ("Kim, kim@example.com", 12)
    assert guest.send("GET", "/session").json()["contact"] == "", "strangers learn nothing"
    joined = {"secret": secret, "username": "guest", "password": PASSWORD}
    assert guest.send("POST", "/links/join", joined).json()["contact"] == "Kim, kim@example.com"


def test_a_name_already_used_keeps_the_invitation(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """The guest can try another name with the same link."""
    body = {"secret": _secret(admin, role="member"), "username": "owner", "password": PASSWORD}
    assert browser().send("POST", "/links/join", body).json()["code"] == "username_taken"
    assert browser().send("POST", "/links/join", body | {"username": "guest"}).status_code == 201


def test_a_link_expires_and_can_be_withdrawn(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """Expired, withdrawn and unknown links look the same."""
    withdrawn, expired = _secret(admin, role="member"), _secret(admin, role="admin")
    [pending] = [e for e in admin.send("GET", "/links").json() if e["role"] == "member"]
    assert admin.send("DELETE", f"/links/{pending['id']}").status_code == 204
    assert admin.send("DELETE", f"/links/{pending['id']}").status_code == 404
    with open_database() as db:
        db.scalars(select(AccountLink)).one().expires_at = utc_now() - timedelta(seconds=1)
        db.commit()
    answers = {
        browser().send("POST", "/links/read", {"secret": secret}).text
        for secret in (withdrawn, expired, "unknown")
    }
    assert len(answers) == 1
    assert admin.send("GET", "/links").json() == []


def test_a_forgotten_password(
    admin: Browser, browser: Callable[..., Browser], invite: Callable[..., Browser]
) -> None:
    """The administrator passes a link on, and never knows the new password."""
    guest = invite("guest")
    first = _secret(admin, user_id=_id(admin, "guest"))
    secret = _secret(admin, user_id=_id(admin, "guest"))
    assert browser().send("POST", "/links/read", {"secret": first}).status_code == 404
    info = browser().send("POST", "/links/read", {"secret": secret}).json()
    assert (info["purpose"], info["username"]) == ("reset", "guest")
    body = {"secret": secret, "password": NEW_PASSWORD}
    assert browser().send("POST", "/links/password", body).status_code == 204
    assert guest.send("GET", "/me").status_code == 401, "every browser is signed out"
    assert browser().sign_in("guest").status_code == 401
    assert browser().sign_in("guest", NEW_PASSWORD).status_code == 200


def test_a_link_does_only_what_it_is_for(admin: Browser, browser: Callable[..., Browser]) -> None:
    """A password link creates no account, and an invitation changes no password."""
    reset, invitation = _secret(admin, user_id=_id(admin, "owner")), _secret(admin, role="member")
    body = {"secret": reset, "username": "guest", "password": PASSWORD}
    assert browser().send("POST", "/links/join", body).status_code == 404
    body = {"secret": invitation, "password": PASSWORD}
    assert browser().send("POST", "/links/password", body).status_code == 404
    both = {"role": "member", "user_id": _id(admin, "owner")}
    assert admin.send("POST", "/links", both).status_code == 422
    assert admin.send("POST", "/links", {}).status_code == 422


def test_a_role_changes_at_once(admin: Browser, invite: Callable[..., Browser]) -> None:
    """Without signing in again."""
    guest = invite("guest")
    path = f"/users/{_id(admin, 'guest')}"
    assert admin.send("PATCH", path, {"role": "admin"}).json()["role"] == "admin"
    assert guest.send("GET", "/users").status_code == 200
    admin.send("PATCH", path, {"role": "viewer"})
    assert guest.send("GET", "/users").status_code == 403


def test_a_disabled_account_is_out_at_once(
    admin: Browser, browser: Callable[..., Browser], invite: Callable[..., Browser]
) -> None:
    """Its browsers, its tokens and the links it made. Nothing else is deleted."""
    second = invite("second", "admin")
    secret = second.send("POST", "/me/tokens", {"name": "script"}).json()["secret"]
    invitation = _secret(second, role="admin")
    path = f"/users/{_id(admin, 'second')}"
    assert admin.send("PATCH", path, {"active": False}).json()["active"] is False
    assert second.send("GET", "/me").status_code == 401
    script = browser(headers={"Authorization": f"Bearer {secret}"})
    assert script.send("GET", "/me").status_code == 401
    assert browser().send("POST", "/links/read", {"secret": invitation}).status_code == 404
    admin.send("PATCH", path, {"active": True})
    assert second.sign_in("second").status_code == 200
    assert script.send("GET", "/me").status_code == 200


def test_an_instance_keeps_an_administrator(admin: Browser) -> None:
    """Whatever the way to lose the last one."""
    path = f"/users/{_id(admin, 'owner')}"
    for method, body in (
        ("PATCH", {"role": "member"}),
        ("PATCH", {"active": False}),
        ("DELETE", None),
    ):
        assert admin.send(method, path, body).json()["code"] == "last_admin"
    assert admin.send("PATCH", path, {"role": "admin", "active": True}).status_code == 200


def test_deleting_an_account(admin: Browser, invite: Callable[..., Browser]) -> None:
    """The person is signed out and the name is free again."""
    guest = invite("guest")
    path = f"/users/{_id(admin, 'guest')}"
    assert admin.send("DELETE", path).status_code == 204
    assert guest.send("GET", "/me").status_code == 401
    assert admin.send("DELETE", path).status_code == 404
    invite("guest")


def test_helping_someone_who_lost_their_phone(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """The administrator can turn two-step sign-in off, and it is recorded."""
    invite("guest")
    assert admin.send("DELETE", f"/users/{_id(admin, 'guest')}/two-step").status_code == 204
    last = admin.send("GET", "/activity").json()[0]
    assert (last["action"], last["actor"], last["target"]) == ("two_step_off", "owner", "guest")
