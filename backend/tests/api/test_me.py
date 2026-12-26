"""One's own account: name, password, two-step sign-in, tokens, export, deletion."""

from collections.abc import Callable
from datetime import timedelta

import pytest
from conftest import PASSWORD, Browser
from sqlalchemy import select

from slicebook.core import crypto
from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models import ApiToken, AuditEntry, User
from slicebook.services import two_step

NEW_PASSWORD = "another long password"


class Clock:
    """The time two-step codes are computed from."""

    now = 1_800_000_000.0

    def code(self, secret: str) -> str:
        return two_step.code_at(secret, int(self.now) // 30)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(two_step.time, "time", lambda: clock.now)
    return clock


def _turn_on(person: Browser, clock: Clock) -> tuple[str, list[str]]:
    secret = person.send("POST", "/me/two-step/secret").json()["secret"]
    body = {"secret": secret, "code": clock.code(secret), "password": PASSWORD}
    answer = person.send("POST", "/me/two-step", body)
    assert answer.status_code == 200, answer.text
    return secret, answer.json()["recovery_codes"]


def test_a_new_name_must_be_free(admin: Browser, invite: Callable[..., Browser]) -> None:
    """Names are compared without case."""
    guest = invite("guest")
    assert guest.send("PATCH", "/me", {"username": "OWNER"}).json()["code"] == "username_taken"
    assert guest.send("PATCH", "/me", {"username": "Visitor"}).json()["username"] == "visitor"
    assert guest.send("PATCH", "/me", {"username": "a b"}).status_code == 422


def test_a_new_password_signs_the_other_browsers_out(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """The current one is asked for, in case the browser was left open."""
    phone = browser()
    phone.sign_in("owner")
    body = {"current_password": "wrong", "new_password": NEW_PASSWORD}
    assert admin.send("POST", "/me/password", body).json()["code"] == "wrong_password"
    body["current_password"] = PASSWORD
    assert admin.send("POST", "/me/password", body).status_code == 204
    assert admin.send("GET", "/me").status_code == 200
    assert phone.send("GET", "/me").status_code == 401
    assert phone.sign_in("owner").status_code == 401
    assert phone.sign_in("owner", NEW_PASSWORD).status_code == 200


def test_an_accent_is_the_same_on_every_keyboard(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """The same letter may come as one character or two."""
    body = {"current_password": PASSWORD, "new_password": "\u00e9t\u00e9 a la plage"}
    assert admin.send("POST", "/me/password", body).status_code == 204
    assert browser().sign_in("owner", "e\u0301te\u0301 a la plage").status_code == 200


def test_the_password_cannot_be_guessed_from_an_open_browser(admin: Browser) -> None:
    """Confirmations are limited like sign-ins."""
    codes = [
        admin.send("POST", "/me/delete", {"password": "wrong"}).json()["code"] for _ in range(6)
    ]
    assert codes == ["wrong_password"] * 5 + ["too_many_attempts"]


def test_signing_out_elsewhere_keeps_this_browser(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """For a phone that was lost or lent."""
    phone = browser()
    phone.sign_in("owner")
    assert admin.send("DELETE", "/me/other-sessions").status_code == 204
    assert phone.send("GET", "/me").status_code == 401
    assert admin.send("GET", "/me").status_code == 200


# The vectors of RFC 6238 for SHA-1, whose last six digits are the usual code.
@pytest.mark.parametrize(
    ("moment", "code"),
    [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")],
)
def test_codes_follow_the_standard(moment: int, code: str) -> None:
    """Any authenticator application must find the same ones."""
    assert two_step.code_at("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", moment // 30) == code


def test_two_step_sign_in(admin: Browser, browser: Callable[..., Browser], clock: Clock) -> None:
    """The password is not enough any more, and a code works once."""
    secret, _codes = _turn_on(admin, clock)
    phone = browser()
    assert phone.sign_in("owner").json()["code"] == "code_required"
    assert phone.sign_in("owner", code="000000").json()["code"] == "wrong_code"
    used = clock.code(secret)
    assert phone.sign_in("owner", code=used).json()["code"] == "wrong_code", "used to turn it on"
    clock.now += 30
    code = clock.code(secret)
    assert phone.sign_in("owner", code=f"{code[:3]} {code[3:]}").json()["state"] == "signed_in"
    assert browser().sign_in("owner", code=code).json()["code"] == "wrong_code", "seen by someone"


def test_a_clock_may_be_slightly_wrong(
    admin: Browser, browser: Callable[..., Browser], clock: Clock
) -> None:
    """One period of thirty seconds either way, not two."""
    secret, _codes = _turn_on(admin, clock)
    clock.now += 300
    code = clock.code(secret)
    clock.now += 60
    assert browser().sign_in("owner", code=code).status_code == 401
    clock.now -= 30
    assert browser().sign_in("owner", code=code).status_code == 200


def test_a_recovery_code_works_once(
    admin: Browser, browser: Callable[..., Browser], clock: Clock
) -> None:
    """Without the phone, typed as it comes."""
    _secret, codes = _turn_on(admin, clock)
    assert len(set(codes)) == 10
    code = codes[3].lower().replace("-", " ")
    account = browser().sign_in("owner", code=code).json()["account"]
    assert account["recovery_codes_left"] == 9
    assert browser().sign_in("owner", code=code).json()["code"] == "wrong_code"


def test_turning_two_step_on_takes_the_right_code_and_password(
    admin: Browser, clock: Clock
) -> None:
    """Otherwise a mistake, or a stranger at the keyboard, would lock the owner out."""
    secret = admin.send("POST", "/me/two-step/secret").json()["secret"]
    body = {"secret": secret, "code": "000000", "password": PASSWORD}
    assert admin.send("POST", "/me/two-step", body).json()["code"] == "wrong_code"
    body |= {"code": clock.code(secret), "password": "wrong"}
    assert admin.send("POST", "/me/two-step", body).json()["code"] == "wrong_password"
    assert admin.send("GET", "/me").json()["two_step"] is False


def test_turning_two_step_off_takes_the_password(
    admin: Browser, browser: Callable[..., Browser], clock: Clock
) -> None:
    """The secret and the recovery codes go with it."""
    _turn_on(admin, clock)
    assert admin.send("POST", "/me/two-step/off", {"password": "wrong"}).status_code == 403
    assert admin.send("POST", "/me/two-step/off", {"password": PASSWORD}).status_code == 204
    assert browser().sign_in("owner").status_code == 200
    with open_database() as db:
        user = db.scalars(select(User)).one()
        assert (user.totp_secret, user.recovery_codes) == (None, [])


def test_the_two_step_secret_is_encrypted(
    admin: Browser, browser: Callable[..., Browser], clock: Clock
) -> None:
    """A copy of the database cannot produce codes. Without the key, nobody can."""
    secret, _codes = _turn_on(admin, clock)
    with open_database() as db:
        assert secret not in (db.scalars(select(User)).one().totp_secret or "")
    get_settings().key_path.unlink()
    crypto._key.cache_clear()
    clock.now += 30
    answer = browser().sign_in("owner", code=clock.code(secret))
    assert answer.json()["code"] == "wrong_code"


def test_a_token_is_shown_once_and_can_be_revoked(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """The list never gives the secret back."""
    created = admin.send("POST", "/me/tokens", {"name": " backup script "}).json()
    assert created["secret"].startswith("sb_")
    assert (created["token"]["name"], created["token"]["scope"]) == ("backup script", "read")
    script = browser(headers={"Authorization": f"Bearer {created['secret']}"})
    assert script.send("GET", "/me").status_code == 200
    listed = admin.send("GET", "/me/tokens")
    assert created["secret"] not in listed.text
    assert listed.json()[0]["last_used_at"] is not None
    assert admin.send("DELETE", f"/me/tokens/{created['token']['id']}").status_code == 204
    assert script.send("GET", "/me").status_code == 401


def test_a_token_expires(admin: Browser, browser: Callable[..., Browser]) -> None:
    """Ninety days unless asked otherwise."""
    created = admin.send("POST", "/me/tokens", {"name": "script"}).json()
    lasting = admin.send("POST", "/me/tokens", {"name": "lasting", "days": None}).json()
    assert lasting["token"]["expires_at"] is None
    with open_database() as db:
        for token in db.scalars(select(ApiToken).where(ApiToken.expires_at.is_not(None))):
            assert token.expires_at is not None
            token.expires_at -= timedelta(days=90)
        db.commit()
    for secret, status in ((created["secret"], 401), (lasting["secret"], 200)):
        script = browser(headers={"Authorization": f"Bearer {secret}"})
        assert script.send("GET", "/me").status_code == status


def test_nobody_revokes_the_token_of_someone_else(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Not even an administrator: they can disable the account instead."""
    token = invite("guest").send("POST", "/me/tokens", {"name": "script"}).json()["token"]
    assert admin.send("DELETE", f"/me/tokens/{token['id']}").status_code == 404


def test_the_export_holds_everything_but_secrets(admin: Browser) -> None:
    """What the instance knows about someone is theirs to read."""
    secret = admin.send("POST", "/me/tokens", {"name": "script"}).json()["secret"]
    export = admin.send("GET", "/me/export")
    data = export.json()
    assert data["account"]["username"] == "owner"
    assert [token["name"] for token in data["tokens"]] == ["script"]
    assert data["projects"] == []
    assert [entry["action"] for entry in data["activity"]] == ["instance_set_up", "token_created"]
    assert secret not in export.text
    assert "argon2" not in export.text


def test_a_deleted_account_leaves_nothing_behind(
    admin: Browser, invite: Callable[..., Browser], browser: Callable[..., Browser]
) -> None:
    """No name, no address, no token name: only the fact that something happened."""
    invite("guest")
    # From somewhere: the test would see nothing otherwise.
    guest = browser(client=("203.0.113.77", 1234))
    guest.sign_in("guest")
    guest.send("POST", "/me/tokens", {"name": "guest's script"})
    assert "203.0.113.77" in admin.send("GET", "/activity").text
    assert guest.send("POST", "/me/delete", {"password": PASSWORD}).status_code == 204
    left = admin.send("GET", "/activity")
    assert left.json()[0]["action"] == "account_deleted"
    assert "203.0.113.77" not in left.text
    assert guest.send("GET", "/session").json()["state"] == "signed_out"
    assert "guest" not in admin.send("GET", "/activity").text
    with open_database() as db:
        assert db.scalars(select(ApiToken)).all() == []
        orphans = db.scalars(select(AuditEntry).where(AuditEntry.actor_id.is_(None))).all()
        assert orphans
        assert all(entry.address is None and entry.detail is None for entry in orphans)


def test_the_last_administrator_stays(admin: Browser, invite: Callable[..., Browser]) -> None:
    """An instance without anyone to run it could not be repaired from the interface."""
    delete = ("POST", "/me/delete", {"password": PASSWORD})
    assert admin.send(*delete).json()["code"] == "last_admin"
    invite("second", "admin")
    assert admin.send(*delete).status_code == 204
