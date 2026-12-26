"""Shared fixtures: every test runs against its own data directory and static files."""

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx2
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from starlette.types import ASGIApp

from slicebook import main
from slicebook.core import crypto, http, limits
from slicebook.core.config import get_settings
from slicebook.core.database import get_engine
from slicebook.integrations.spoolman import looks
from slicebook.services import backups, checkup, handovers, integrations, passwords, updates

PASSWORD = "correct horse battery"


def _forget() -> None:
    """Drop everything the application keeps in memory."""
    get_settings.cache_clear()
    get_engine.cache_clear()
    crypto._key.cache_clear()
    limits.reset_all()
    http.trust_proxies(())
    backups.forget()
    checkup.forget()
    handovers.forget()
    integrations.forget()
    looks.forget()
    updates.forget()


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Point the settings at a throwaway directory."""
    monkeypatch.setenv("SLICEBOOK_ENV", "test")
    monkeypatch.setenv("SLICEBOOK_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SLICEBOOK_LIBRARY_DIR", str(tmp_path / "library"))
    monkeypatch.setenv("SLICEBOOK_STATIC_DIR", str(tmp_path / "static"))
    # A real hash takes as long as it should, which tests do not need.
    monkeypatch.setattr(
        passwords, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    )
    _forget()
    yield
    get_engine().dispose()
    _forget()


@pytest.fixture
def static_dir(tmp_path: Path) -> Path:
    """A minimal build of both frontends."""
    root = tmp_path / "static"
    for name in ("app", "share"):
        assets = root / name / "assets"
        assets.mkdir(parents=True)
        (assets / "main-abc123.js").write_text(f"// {name}", encoding="utf-8")
        (assets / "reader.worker-abc123.js").write_text("// reader", encoding="utf-8")
        at = "/s/assets" if name == "share" else "/assets"
        start = f'<script type="module" crossorigin src="{at}/index-{name}.js"></script>'
        page = f"<title>{name}</title>{start}"
        (root / name / "index.html").write_text(page, encoding="utf-8")
    (root / "app" / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (root / "app" / "licenses").mkdir()
    (root / "app" / "licenses" / "font.txt").write_text("OFL", encoding="utf-8")
    (root / "secret.txt").write_text("outside the build", encoding="utf-8")
    return root


@contextmanager
def _started(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """An instance that has looked for the copy of the day, and made none: it has no account yet.

    It does so in the background. On a busy computer, it would find the account that a test has just
    created, and make a copy that the test knows nothing of.
    """
    looked, copy = threading.Event(), main._copy

    def look() -> None:
        try:
            copy()
        finally:
            looked.set()

    monkeypatch.setattr(main, "_copy", look)
    with TestClient(main.create_app(), raise_server_exceptions=False) as test_client:
        assert looked.wait(30), "nobody looked for the copy of the day"
        yield test_client


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """The API alone, database migrated."""
    with _started(monkeypatch) as test_client:
        yield test_client


@pytest.fixture
def web_client(static_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """The API with both frontends."""
    with _started(monkeypatch) as test_client:
        yield test_client


class Browser:
    """A browser with its own cookies, that proves its requests like the interface does."""

    def __init__(self, app: ASGIApp, **options: Any) -> None:
        self.http = TestClient(app, raise_server_exceptions=False, **options)

    def send(self, method: str, path: str, body: object = None) -> httpx2.Response:
        """Call the API and keep the CSRF token it gives."""
        response = self.http.request(method, f"/api/v1{path}", json=body)
        data = response.json() if response.content else None
        if isinstance(data, dict) and data.get("csrf_token"):
            self.http.headers["X-CSRF-Token"] = data["csrf_token"]
        return response

    def send_raw(self, path: str, headers: dict[str, str] | None = None) -> httpx2.Response:
        """Download something that is not JSON."""
        return self.http.get(f"/api/v1{path}", headers=headers)

    def sign_in(
        self,
        username: str,
        password: str = PASSWORD,
        code: str | None = None,
        *,
        stay: bool = False,
    ) -> httpx2.Response:
        """Sign in and return the answer."""
        body = {"username": username, "password": password, "code": code, "stay": stay}
        return self.send("POST", "/session", body)


@pytest.fixture
def browser(client: TestClient) -> Callable[..., Browser]:
    """Make browsers on a running instance."""
    return lambda **options: Browser(client.app, **options)


@pytest.fixture
def admin(browser: Callable[..., Browser]) -> Browser:
    """The owner of a new instance, signed in."""
    owner = browser()
    code = get_settings().setup_code_path.read_text(encoding="ascii")
    body = {"code": code, "username": "owner", "password": PASSWORD}
    answer = owner.send("POST", "/setup", body)
    assert answer.status_code == 201, answer.text
    return owner


@pytest.fixture
def invite(admin: Browser, browser: Callable[..., Browser]) -> Callable[..., Browser]:
    """Add people to the instance through an invitation, and return their browser."""

    def join(username: str, role: str = "member") -> Browser:
        path = admin.send("POST", "/links", {"role": role}).json()["path"]
        guest = browser()
        body = {"secret": path.partition("#")[2], "username": username, "password": PASSWORD}
        assert guest.send("POST", "/links/join", body).status_code == 201
        return guest

    return join
