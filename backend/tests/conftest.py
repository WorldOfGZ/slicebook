"""Shared fixtures: every test runs against its own data directory and static files."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from slicebook.core.config import get_settings
from slicebook.core.database import get_engine
from slicebook.main import create_app


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Point the settings at a throwaway directory."""
    monkeypatch.setenv("SLICEBOOK_ENV", "test")
    monkeypatch.setenv("SLICEBOOK_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SLICEBOOK_LIBRARY_DIR", str(tmp_path / "library"))
    monkeypatch.setenv("SLICEBOOK_STATIC_DIR", str(tmp_path / "static"))
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield
    get_engine().dispose()
    get_engine.cache_clear()
    get_settings.cache_clear()


@pytest.fixture
def static_dir(tmp_path: Path) -> Path:
    """A minimal build of both frontends."""
    root = tmp_path / "static"
    for name in ("app", "share"):
        assets = root / name / "assets"
        assets.mkdir(parents=True)
        (assets / "main-abc123.js").write_text(f"// {name}", encoding="utf-8")
        (root / name / "index.html").write_text(f"<title>{name}</title>", encoding="utf-8")
    (root / "app" / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (root / "app" / "licenses").mkdir()
    (root / "app" / "licenses" / "font.txt").write_text("OFL", encoding="utf-8")
    (root / "secret.txt").write_text("outside the build", encoding="utf-8")
    return root


@pytest.fixture
def client() -> Iterator[TestClient]:
    """The API alone, database migrated."""
    with TestClient(create_app(), raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def web_client(static_dir: Path) -> Iterator[TestClient]:
    """The API with both frontends."""
    with TestClient(create_app(), raise_server_exceptions=False) as test_client:
        yield test_client
