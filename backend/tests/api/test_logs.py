"""The logs, as administrators read them, clear them and show them to someone."""

import errno
import shutil
from collections.abc import Callable
from typing import Any

import pytest
from conftest import PASSWORD, Browser
from fastapi.testclient import TestClient
from library import add_version, new_project
from sqlalchemy import text

from slicebook import __version__
from slicebook.core import limits
from slicebook.core.database import open_database
from slicebook.core.logging import configure_logging, get_logger, log_file
from slicebook.main import create_app
from slicebook.services import logs, projects

PROBLEM = {
    "name": "TypeError",
    "reason": "Cannot read properties of undefined (reading 'size')",
    "stack": "TypeError: x\n    at show (https://prints.example.com/assets/index-Ab_1.js:12:345)",
    "page": "/projects/:id",
}


def _lines(browser: Browser, query: str = "") -> list[dict[str, Any]]:
    answer = browser.send("GET", f"/logs{query}")
    assert answer.status_code == 200, answer.text
    return answer.json()


def _requests(browser: Browser, query: str = "?level=info") -> list[tuple[str, str, str | None]]:
    """What the requests left, from the first one."""
    return [
        (one["details"]["method"], one["details"]["status"], one["details"].get("code"))
        for one in reversed(_lines(browser, query))
        if one["event"] == "request"
    ]


def _level(admin: Browser, level: str) -> None:
    settings = admin.send("GET", "/settings").json()["settings"]
    answer = admin.send("PUT", "/settings", {**settings, "log_level": level})
    assert answer.status_code == 200, answer.text


def test_only_administrators_read_and_clear(
    client: TestClient, invite: Callable[..., Browser]
) -> None:
    """The others can only report what happens to them, and a stranger nothing."""
    bob = invite("bob")
    for method, path in (("GET", "/logs"), ("GET", "/logs/report"), ("DELETE", "/logs")):
        assert bob.send(method, path).status_code == 403, path
        assert client.request(method, f"/api/v1{path}").status_code == 401, path
    assert bob.send("POST", "/logs", PROBLEM).status_code == 204
    assert client.post("/api/v1/logs", json=PROBLEM).status_code == 401


def test_what_was_changed_or_refused_has_a_line_and_why(admin: Browser) -> None:
    """Reading leaves none: it would bury the rest."""
    admin.send("DELETE", "/logs")
    project = new_project(admin)
    admin.send("GET", f"/projects/{project['id']}")
    admin.send("POST", "/projects", {"title": ""})
    admin.send("POST", "/projects", {"title": "A gift", "invented by someone": 1, "status": "x"})
    admin.sign_in("owner", "a wrong password")
    admin.send("GET", "/projects/0193e7a4-0000-7000-8000-000000000000")
    assert _requests(admin) == [
        ("POST", "201", None),
        ("POST", "422", "invalid_request"),
        ("POST", "422", "invalid_request"),
        ("POST", "401", "wrong_credentials"),
        ("GET", "404", "not_found"),
    ]
    written = str(_lines(admin))
    assert "body.title: string_too_short" in written
    for private in ("Desk lamp", "gift", "invented", "owner", "wrong password", PASSWORD):
        assert private not in written, private


def test_details_are_a_choice(admin: Browser, static_dir: object) -> None:
    """With them, every request has its line, but for the pieces of files and other repetitions."""
    assert static_dir
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        _level(admin, "debug")
        project = new_project(admin)
        add_version(admin, project)
        client.get("/wp-login.php")
        client.get("/")
        assert ("GET", "404", None) not in _requests(admin)
        every = _requests(admin, "")
        assert ("GET", "200", None) in every
        assert ("GET", "404", "not_found") in every or ("GET", "404", None) in every
        # The pieces are there too, among the details.
        assert _requests(admin).count(("PUT", "200", None)) < every.count(("PUT", "200", None))
        _level(admin, "error")
        before = len(_lines(admin))
        admin.send("POST", "/projects", {"title": ""})
        assert len(_lines(admin)) == before


def test_the_level_is_the_same_after_a_restart(admin: Browser) -> None:
    """It is a setting like the others."""
    _level(admin, "warning")
    with TestClient(create_app()):
        get_logger("slicebook.test").info("not this one")
        get_logger("slicebook.test").warning("this one")
        assert [one["event"] for one in _lines(admin)[:2]].count("this one") == 1
        assert "not this one" not in str(_lines(admin))


def test_an_error_nobody_expected_is_told_once_and_without_names(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The message of the error holds the name of a file."""
    admin.send("DELETE", "/logs")

    def broken(*_args: object, **_kwargs: object) -> None:
        raise FileNotFoundError(errno.ENOENT, "No such file", "/library/a-gift.stl")

    monkeypatch.setattr(projects, "create", broken)
    assert admin.send("POST", "/projects", {"title": "Gift"}).status_code == 500
    errors = _lines(admin, "?level=error")
    assert [one["event"] for one in errors] == ["unhandled error", "request"]
    assert errors[1]["details"]["status"] == "500"
    trace = errors[0]["trace"]
    assert trace.startswith("FileNotFoundError: ENOENT\n")
    assert "slicebook/api/v1/projects.py:" in trace
    assert "gift" not in str(errors).lower()


def test_lines_come_by_pages(admin: Browser) -> None:
    """Without a gap nor a line twice."""
    for number in range(7):
        get_logger("slicebook.test").warning("counted", number=number)
    first = _lines(admin, "?level=warning&limit=3")
    second = _lines(admin, f"?level=warning&limit=3&before={first[-1]['id']}")
    numbers = [one["details"]["number"] for one in (*first, *second)]
    assert numbers == ["6", "5", "4", "3", "2", "1"]
    assert first[0]["source"] == "test"
    assert first[0]["at"].endswith("Z")
    assert admin.send("GET", "/logs?before=nonsense").status_code == 422
    assert admin.send("GET", "/logs?level=critical").status_code == 422


def test_clearing_is_remembered_elsewhere(admin: Browser) -> None:
    """Whoever hides something leaves their name in the activity log."""
    get_logger("slicebook.test").warning("before")
    assert admin.send("DELETE", "/logs").status_code == 204
    # Really empty, without a line about it.
    assert _lines(admin) == []
    last = admin.send("GET", "/activity").json()[0]
    assert (last["action"], last["actor"]) == ("logs_cleared", "owner")


def test_logs_that_cannot_be_cleared_say_so(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A disk that only reads."""

    def refused() -> None:
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(log_file(), "clear", refused)
    assert admin.send("DELETE", "/logs").json()["code"] == "library_unavailable"


# What the interface reports


def test_the_interface_reports_its_problems(admin: Browser) -> None:
    """Where in the program and on which kind of page, without what the message quotes."""
    admin.send("DELETE", "/logs")
    assert admin.send("POST", "/logs", PROBLEM).status_code == 204
    quoted = {"name": "SyntaxError", "reason": 'Unexpected token, "Secret gift" is not valid JSON'}
    assert admin.send("POST", "/logs", {**quoted, "level": "warning"}).status_code == 204
    second, first = (one for one in _lines(admin) if one["source"] == "browser")
    assert first["level"] == "error"
    assert first["details"] == {
        "error": "TypeError",
        "reason": "Cannot read properties of undefined (reading 'size')",
        "page": "/projects/:id",
    }
    assert first["trace"] == "  index-Ab_1.js:12:345"
    assert (second["level"], second["trace"]) == ("warning", None)
    assert "gift" not in str(second)
    assert "prints.example.com" not in str(_lines(admin))


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": "not a name"},
        {"name": ""},
        {"page": "/projects/a gift"},
        {"level": "debug"},
        {"stack": "x" * 20_001},
    ],
)
def test_reports_only_have_what_is_expected(admin: Browser, wrong: dict[str, str]) -> None:
    """Nobody writes what they want there."""
    assert admin.send("POST", "/logs", {**PROBLEM, **wrong}).status_code == 422


def test_a_page_that_fails_in_a_loop_is_stopped(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first lines are worth more than the thousandth."""
    monkeypatch.setattr(limits, "browsers", limits.Limiter(2, 60))
    answers = [admin.send("POST", "/logs", PROBLEM).status_code for _ in range(4)]
    assert answers == [204, 204, 429, 429]


# The text to give to someone


def test_the_report_says_what_one_would_ask_first(admin: Browser) -> None:
    """The versions, the system and the room. Neither an address nor what is in the library."""
    settings = admin.send("GET", "/settings").json()["settings"]
    private = {"public_address": "https://prints.example.com", "trusted_proxies": ["192.0.2.7/32"]}
    admin.send("PUT", "/settings", {**settings, **private})
    admin.send("PUT", "/integrations/cost", {"enabled": True, "settings": {}})
    new_project(admin, "A gift")
    get_logger("slicebook.test").error("it broke", exc_info=KeyError("a gift"), error="KeyError")
    answer = admin.send_raw("/logs/report?level=warning")
    assert answer.headers["content-type"].startswith("text/plain")
    head, _, lines = answer.text.partition("\n\n")
    with open_database() as db:
        revision = db.scalar(text("SELECT version_num FROM alembic_version"))
    assert head.startswith(f"Slicebook {__version__}, database {revision}\n")
    for expected in ("Python 3.", "SQLite 3.", "Free: ", "Integrations: cost", "Level: info"):
        assert expected in head, expected
    assert lines.splitlines()[-2].endswith("ERROR   test: it broke error=KeyError")
    assert lines.splitlines()[-1] == "    KeyError"
    for secret in ("prints.example.com", "192.0.2.7", "gift", "owner", "lamp"):
        assert secret not in answer.text, secret


def test_a_report_fits_in_an_issue(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """The last lines matter more than the first ones."""
    monkeypatch.setattr(logs, "_LONGEST_REPORT", 1000)
    for number in range(50):
        get_logger("slicebook.test").warning("counted", number=number)
    lines = admin.send_raw("/logs/report?level=warning").text.partition("\n\n")[2].splitlines()
    assert lines[0] == "(older lines are left out)"
    assert lines[-1].endswith("number=49")
    assert 5 < len(lines) < 25


def test_nobody_writes_a_line_in_the_name_of_the_application(admin: Browser) -> None:
    """An address may hold the end of a line, or what closes a block of code on GitHub."""
    _level(admin, "debug")
    admin.http.get("/api/v1/%0A2026-12-23%2008:00:00%20ERROR%20forged%60%60%60")
    lines = admin.send_raw("/logs/report").text.splitlines()
    (line,) = [one for one in lines if "forged" in one]
    assert "INFO    core.http: request method=GET" in line
    assert "`" not in line


def test_the_report_of_an_instance_in_a_bad_state(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """That is when it is needed: neither the logs nor the disks have to be there."""

    def away(_folder: object) -> None:
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(shutil, "disk_usage", away)
    monkeypatch.setattr(logs, "log_file", lambda: None)
    told = admin.send_raw("/logs/report").text
    assert "Free: unknown for data, unknown for library" in told
    assert told.endswith("\n\n(no line)\n")
    assert _lines(admin) == []
    assert admin.send("DELETE", "/logs").status_code == 204


def test_lines_of_libraries_are_read_too(admin: Browser) -> None:
    """With their own idea of what is serious."""
    configure_logging()
    get_logger("library").critical("the end", where="here")
    (line,) = _lines(admin, "?level=error")
    assert (line["level"], line["source"], line["event"]) == ("error", "library", "the end")
