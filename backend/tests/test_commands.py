"""Commands run inside the container."""

import re
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import Browser
from fastapi.testclient import TestClient
from sqlalchemy import select

import slicebook
from slicebook.__main__ import main
from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models import User


def test_the_setup_code_can_be_read_again(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    """For a log that is hard to reach, or too long."""
    capsys.readouterr()
    main(["setup-code"])
    code = get_settings().setup_code_path.read_text(encoding="ascii")
    assert capsys.readouterr().out.splitlines()[-1] == code


def test_there_is_no_setup_code_once_the_instance_is_owned(
    admin: Browser, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command says so instead of making a new one."""
    main(["setup-code"])
    assert "already has an account" in capsys.readouterr().out
    assert not get_settings().setup_code_path.exists()


def test_the_owner_can_get_back_in(admin: Browser, capsys: pytest.CaptureFixture[str]) -> None:
    """A password forgotten by the only administrator must not mean a lost instance."""
    with open_database() as db:
        db.scalars(select(User)).one().totp_secret = "an application that was lost"
        db.commit()
    main(["new-password", "Owner", "--two-step-off"])
    path = capsys.readouterr().out.split()[-1]
    assert path.startswith("/new-password#")
    body = {"secret": path.partition("#")[2], "password": "another long password"}
    assert admin.send("POST", "/links/password", body).status_code == 204
    assert admin.sign_in("owner", "another long password").json()["state"] == "signed_in"


def test_the_only_administrator_needs_no_name(
    admin: Browser, capsys: pytest.CaptureFixture[str]
) -> None:
    """It can be forgotten too. The link is whole when the address is known, and works at once."""
    settings = admin.send("GET", "/settings").json()["settings"]
    admin.send("PUT", "/settings", {**settings, "public_address": "https://prints.example.com"})
    for _ in range(5):
        admin.sign_in("owner", "wrong password")
    assert admin.sign_in("owner").json()["code"] == "too_many_attempts"
    main(["new-password"])
    told = capsys.readouterr().out
    assert "New password for owner" in told
    link = told.split()[-1]
    assert link.startswith("https://prints.example.com/new-password#")
    body = {"secret": link.partition("#")[2], "password": "another long password"}
    admin.send("POST", "/links/password", body)
    assert admin.sign_in("owner", "another long password").json()["state"] == "signed_in"


def test_a_lost_phone_keeps_the_password(
    admin: Browser, browser: Callable[..., Browser], capsys: pytest.CaptureFixture[str]
) -> None:
    """When the recovery codes are lost as well."""
    main(["two-step-off"])
    assert "already off for owner" in capsys.readouterr().out
    with open_database() as db:
        db.scalars(select(User)).one().totp_secret = "an application that was lost"
        db.commit()
    phone = browser()
    assert phone.sign_in("owner").json()["code"] == "code_required"
    main(["two-step-off"])
    assert "is off for owner" in capsys.readouterr().out
    assert phone.sign_in("owner").json()["state"] == "signed_in"
    assert admin.send("GET", "/activity").json()[1]["action"] == "two_step_off"


def test_a_name_is_needed_when_it_is_not_obvious(
    client: TestClient, invite: Callable[..., Browser]
) -> None:
    """The names are said to someone who can already read the whole database."""
    invite("sam", "admin")
    known = "Administrators: owner, sam."
    with pytest.raises(SystemExit, match=re.escape(f"Add a name to the command. {known}")):
        main(["new-password"])
    with pytest.raises(SystemExit, match=re.escape(f"called nobody. {known}")):
        main(["two-step-off", "nobody"])


def test_an_unknown_name_is_an_error(client: TestClient) -> None:
    """Also before anyone has an account."""
    with pytest.raises(SystemExit, match=r"called nobody\. Administrators: none"):
        main(["new-password", "nobody"])


def test_the_version_comes_from_the_image_or_the_repository(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """And a copy of the code alone still starts."""
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    assert slicebook._read_version() == "1.2.3"
    monkeypatch.delenv("APP_VERSION")
    monkeypatch.setattr(slicebook, "__file__", str(tmp_path / "a" / "b" / "__init__.py"))
    assert slicebook._read_version() == "0.0.0-dev"
    (tmp_path / "VERSION").write_text("2.0.0\n", encoding="utf-8")
    assert slicebook._read_version() == "2.0.0"
