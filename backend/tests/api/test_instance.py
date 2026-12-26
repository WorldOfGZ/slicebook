"""Settings, audit log and clean-up."""

from collections.abc import Callable
from datetime import timedelta

import pytest
from conftest import PASSWORD, Browser
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from slicebook.core.database import open_database
from slicebook.main import create_app
from slicebook.models import AccountLink, AuditEntry, WebSession

PROXY = "172.18.0.1"


def _settings(**changes: object) -> dict[str, object]:
    return {
        "trusted_proxies": [],
        "audit_days": 90,
        "trash_days": 30,
        "print_journal": True,
        "public_address": None,
        "public_sharing": None,
        "contact": "",
        "max_upload_mb": 500,
        "check_updates": None,
        "daily_copy": True,
        "log_level": "info",
        **changes,
    }


def test_settings_have_defaults_and_apply_at_once(
    admin: Browser, browser: Callable[..., Browser]
) -> None:
    """The word of a proxy counts from the moment it is trusted, and after a restart."""
    assert admin.send("GET", "/settings").json()["settings"] == _settings()
    phone = browser(client=(PROXY, 1234), headers={"X-Forwarded-For": "203.0.113.7"})
    phone.sign_in("owner")
    assert phone.send("GET", "/settings").json()["seen_address"] == PROXY
    trusting = _settings(trusted_proxies=[f"{PROXY}/32"])
    assert admin.send("PUT", "/settings", trusting).json() == trusting
    assert phone.send("GET", "/settings").json()["seen_address"] == "203.0.113.7"
    with TestClient(create_app()):
        assert phone.send("GET", "/settings").json()["seen_address"] == "203.0.113.7"


@pytest.mark.parametrize(
    "wrong",
    [
        {"trusted_proxies": ["everyone"]},
        {"audit_days": 0},
        {"audit_days": 9999},
        {"public_address": "prints.example.com"},
        {"public_address": "https://example.com/slicebook"},
        {"public_address": "javascript:alert(1)//x"},
        {"log_level": "everything"},
        {"public_sharing": "sometimes"},
        {"contact": "x" * 201},
        {"contact": "Kim\nand someone else"},
    ],
)
def test_wrong_settings_are_refused(admin: Browser, wrong: dict[str, object]) -> None:
    """Nothing is half saved."""
    assert admin.send("PUT", "/settings", _settings(**wrong)).status_code == 422
    assert admin.send("GET", "/settings").json()["settings"] == _settings()


def test_who_shares_knows_the_public_address(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """Links lead there, also when they are made at home."""
    bob = invite("bob")
    assert bob.send("GET", "/session").json()["public_address"] is None
    address = "https://prints.example.com"
    admin.send("PUT", "/settings", _settings(public_address=address))
    assert bob.send("GET", "/session").json()["public_address"] == address


def test_the_log_tells_who_did_what(admin: Browser, browser: Callable[..., Browser]) -> None:
    """With the address, which helps to recognise an attack."""
    stranger = browser(client=("198.51.100.4", 1234))
    stranger.sign_in("owner", "wrong password")
    stranger.sign_in("my secret password", "typed in the wrong field")
    admin.send("PUT", "/settings", _settings(audit_days=30))
    admin.send("PUT", "/settings", _settings(audit_days=30))
    entries = admin.send("GET", "/activity").json()
    assert [(e["action"], e["actor"], e["detail"], e["address"]) for e in entries] == [
        ("settings_changed", "owner", "audit_days", None),
        ("sign_in_failed", None, None, "198.51.100.4"),
        ("sign_in_failed", "owner", None, "198.51.100.4"),
        ("instance_set_up", "owner", None, None),
    ]
    older = admin.send("GET", f"/activity?before={entries[1]['id']}&limit=1").json()
    assert older == [entries[2]]


def test_what_is_out_of_date_goes_away(admin: Browser, browser: Callable[..., Browser]) -> None:
    """At startup, then every day: old entries, forgotten browsers, expired links."""
    browser().sign_in("owner")
    admin.send("POST", "/links", {"role": "member"})
    with open_database() as db:
        for entry in db.scalars(select(AuditEntry)):
            entry.created_at -= timedelta(days=91)
        sessions = db.scalars(select(WebSession).order_by(WebSession.id)).all()
        sessions[1].last_used_at -= timedelta(days=31)
        db.scalars(select(AccountLink)).one().expires_at -= timedelta(days=8)
        db.commit()
    with TestClient(create_app()), open_database() as db:
        counts = [
            db.scalar(select(func.count()).select_from(table))
            for table in (AuditEntry, AccountLink, WebSession)
        ]
    assert counts == [0, 0, 1]
    assert admin.send("GET", "/me").status_code == 200


def test_no_secret_reaches_the_logs(admin: Browser, caplog: pytest.LogCaptureFixture) -> None:
    """The setup code is the only exception, for the container alone, and it is already useless."""
    path = admin.send("POST", "/links", {"role": "member"}).json()["path"]
    admin.sign_in("owner", "wrong password")
    assert "/api/v1/session" in caplog.text
    for secret in (path.partition("#")[2], "owner", "wrong password", PASSWORD):
        assert secret not in caplog.text
