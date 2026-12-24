"""New versions: what is asked of GitHub, when, and what is understood of the answer."""

import json
import re
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from conftest import Browser

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models.base import utc_now
from slicebook.services import releases, updates

CHANGELOG = Path(__file__).resolve().parents[3] / "CHANGELOG.md"
# As in the file of the tag v1.2.0: its own entries are not filed yet.
TEXT = """# Changelog

## [Unreleased]

### Features

- Timelapses of a print are kept
  next to its photos ([how](docs/PRINTS.md)).

### Fixes

- None.

### Breaking changes

- The container runs as user `1000`.

## 1.1.0 (2027-01-30)

### Features

- A plate can be saved as STL.
- Projects have an order ([more](https://example.org/order)).

### Something else

- Not for us.

## Notes

- Neither is this.

## 1.0.0 (2027-01-02)

### Fixes

- Everything.
"""


class FakeGitHub:
    """Its last release, what it was asked, and how it misbehaves."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.headers: list[dict[str, str]] = []
        self.tag = "v1.2.0"
        self.status = 200
        self.text: str | None = TEXT


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGitHub]:
    """A pretend GitHub, asked by a Slicebook 1.0.0."""
    fake = FakeGitHub()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            fake.asked.append(self.path)
            fake.headers.append({name.lower(): value for name, value in self.headers.items()})
            status, body = fake.status, ""
            if self.path == "/repo/releases/latest":
                body = json.dumps({"tag_name": fake.tag, "published_at": "2027-02-20T18:00:00Z"})
            elif fake.text is None:
                status = 404
            else:
                body = fake.text
            self.send_response(status)
            self.send_header("content-length", str(len(body.encode())))
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, format: str, *args: object) -> None:
            """Say nothing."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    monkeypatch.setenv(
        "SLICEBOOK_RELEASES_URL", f"http://127.0.0.1:{server.server_address[1]}/repo"
    )
    get_settings.cache_clear()
    monkeypatch.setattr(updates, "__version__", "1.0.0")
    thread = Thread(target=server.serve_forever)
    thread.start()
    yield fake
    server.shutdown()
    server.server_close()
    thread.join()


def _look() -> None:
    with open_database() as db:
        updates.look(db)


def test_nothing_is_asked_until_someone_wants_it(admin: Browser, github: FakeGitHub) -> None:
    """Privacy by Design: neither before the question, nor after a no."""
    known = admin.send("GET", "/updates").json()
    assert (known["enabled"], known["available"], known["releases"]) == (None, None, [])
    assert admin.send("GET", "/session").json()["version"]["asked"] is False
    _look()
    refused = admin.send("PUT", "/updates", {"enabled": False}).json()
    assert (refused["enabled"], refused["checked_at"]) == (False, None)
    _look()
    assert admin.send("GET", "/session").json()["version"]["asked"] is True
    assert github.asked == []


def test_a_new_version_says_what_changed(admin: Browser, github: FakeGitHub) -> None:
    """Every version since the one in use, with what has to be done before."""
    known = admin.send("PUT", "/updates", {"enabled": True}).json()
    assert (known["available"], known["problem"]) == ("1.2.0", None)
    assert known["page"].endswith("/WorldOfGZ/slicebook/releases/tag/v1.2.0")
    last, before = known["releases"]
    assert (last["version"], last["date"]) == ("1.2.0", "2027-02-20")
    assert last["breaking"] == ["The container runs as user `1000`."]
    link = "https://github.com/WorldOfGZ/slicebook/blob/v1.2.0/docs/PRINTS.md"
    assert last["features"] == [
        f"Timelapses of a print are kept next to its photos ([how]({link}))."
    ]
    assert last["fixes"] == []
    assert (before["version"], before["date"]) == ("1.1.0", "2027-01-30")
    assert before["features"][1] == "Projects have an order ([more](https://example.org/order))."
    assert admin.send("GET", "/session").json()["version"]["available"] == "1.2.0"
    # Nothing is said of this instance, not even its version.
    assert github.asked == ["/repo/releases/latest", "/repo/contents/CHANGELOG.md?ref=v1.2.0"]
    for headers in github.headers:
        assert headers["user-agent"] == "Slicebook"
        assert set(headers) <= {"host", "user-agent", "accept", "accept-encoding", "connection"}
    admin.send("PUT", "/updates", {"enabled": False})
    assert admin.send("GET", "/session").json()["version"]["available"] is None


def test_the_last_version_has_nothing_to_say(admin: Browser, github: FakeGitHub) -> None:
    """The changelog is not even asked."""
    github.tag = "v1.0.0"
    known = admin.send("PUT", "/updates", {"enabled": True}).json()
    assert (known["available"], known["problem"], known["releases"]) == (None, None, [])
    assert github.asked == ["/repo/releases/latest"]


def test_a_failure_forgets_nothing(admin: Browser, github: FakeGitHub) -> None:
    """It is tried again sooner than the next day."""
    admin.send("PUT", "/updates", {"enabled": True})
    for status, problem in ((403, "refused"), (404, "unexpected")):
        github.status = status
        _look()
        known = admin.send("GET", "/updates").json()
        assert (known["problem"], known["available"]) == (problem, "1.2.0")
    github.status = 200
    github.tag = "nightly"
    _look()
    assert admin.send("GET", "/updates").json()["problem"] == "unexpected"
    github.tag = "v1.3.0"
    github.text = None
    _look()
    known = admin.send("GET", "/updates").json()
    assert (known["available"], known["releases"]) == ("1.3.0", [])


def test_it_is_asked_once_a_day(
    admin: Browser, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every hour while there is no answer."""
    assert updates.due()
    admin.send("PUT", "/updates", {"enabled": True})

    def due_in(**wait: float) -> bool:
        with monkeypatch.context() as later:
            later.setattr(updates, "utc_now", lambda: utc_now() + timedelta(**wait))
            return updates.due()

    assert not due_in(hours=22)
    assert due_in(hours=24)
    github.status = 500
    _look()
    assert not due_in(minutes=30)
    assert due_in(hours=1)


def test_only_administrators_are_told(
    admin: Browser, invite: Callable[..., Browser], github: FakeGitHub
) -> None:
    """The version in use is nobody else's business."""
    admin.send("PUT", "/updates", {"enabled": True})
    bob = invite("bob")
    assert bob.send("GET", "/session").json()["version"] is None
    assert bob.send("GET", "/updates").status_code == 403
    assert bob.send("PUT", "/updates", {"enabled": False}).status_code == 403
    assert len(github.asked) == 2


def test_what_was_read_is_read_on_every_device(
    admin: Browser, browser: Callable[..., Browser], invite: Callable[..., Browser]
) -> None:
    """It follows the account, and a device that is late takes nothing back."""

    def read(who: Browser, version: str) -> int:
        return who.send("POST", "/updates/read", {"version": version}).status_code

    def known(who: Browser) -> str | None:
        return who.send("GET", "/session").json()["version"]["read"]

    phone = browser()
    assert phone.sign_in("owner").status_code == 200
    assert known(phone) is None
    assert read(admin, "1.2.0") == 204
    assert known(phone) == "1.2.0"
    assert read(phone, "1.10.0-dev") == 204
    assert read(admin, "1.9.0") == 204
    assert (known(admin), known(phone)) == ("1.10.0-dev", "1.10.0-dev")
    # It is a thing that the instance knows about someone.
    assert admin.send("GET", "/me/export").json()["news_read"] == "1.10.0-dev"
    for wrong in ("", "latest", "1.2.0" + "0" * 40):
        assert read(admin, wrong) == 422
    # Another administrator reads for themselves, and the others have nothing to read.
    assert known(invite("carol", role="admin")) is None
    assert read(invite("bob"), "1.2.0") == 403


def test_the_version_in_use_brings_its_notes(
    admin: Browser, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Without asking anyone."""
    copy = tmp_path / "CHANGELOG.md"
    copy.write_text(TEXT, encoding="utf-8")
    monkeypatch.setattr(updates, "_changelog", lambda: copy)
    monkeypatch.setattr(updates, "__version__", "1.2.0")
    notes = admin.send("GET", "/updates").json()["notes"]
    assert [(one["version"], one["date"]) for one in notes] == [
        ("1.2.0", None),
        ("1.1.0", "2027-01-30"),
        ("1.0.0", "2027-01-02"),
    ]
    copy.unlink()
    assert admin.send("GET", "/updates").json()["notes"] == []
    assert github.asked == []


def test_versions_are_compared() -> None:
    """A development version comes before every other."""
    versions = ["1.10.0", "0.0.0-dev", "v1.9.2", "1.9.10", "whatever"]
    assert sorted(versions, key=releases.number)[-3:] == ["v1.9.2", "1.9.10", "1.10.0"]


def test_our_own_changelog_can_be_read() -> None:
    """What it says is shown to people: an entry written otherwise would be lost."""
    text = CHANGELOG.read_text(encoding="utf-8")
    headings = re.findall(r"^#{2,}.*$", text, re.MULTILINE)
    released = r"## \d+\.\d+\.\d+ \(\d{4}-\d{2}-\d{2}\)"
    for heading in headings:
        assert heading.removeprefix("### ") in releases.GROUPS or re.fullmatch(
            rf"## \[Unreleased\]|{released}", heading
        ), heading
    found = releases.read(text, "9.9.9", date(2027, 1, 1))
    entries = [
        one for release in found for one in release.features + release.fixes + release.breaking
    ]
    assert len(entries) == len(re.findall(r"^- (?!None\.$)", text, re.MULTILINE))
    assert updates._changelog() == CHANGELOG
