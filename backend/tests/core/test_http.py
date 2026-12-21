"""Security headers and request log."""

import pytest
import structlog
from fastapi.testclient import TestClient

from slicebook.core.http import loggable_path
from slicebook.main import create_app


@pytest.mark.parametrize("path", ["/", "/s/token", "/assets/main-abc123.js", "/api/v1/nope"])
def test_every_response_carries_the_security_headers(web_client: TestClient, path: str) -> None:
    """Pages, public pages, files and errors are all covered."""
    headers = web_client.get(path).headers
    policy = headers["content-security-policy"]
    assert "default-src 'none'" in policy
    assert "unsafe-inline" not in policy
    assert "http" not in policy, "no other origin may be allowed"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-robots-tag"] == "noindex, nofollow"


def test_api_answers_are_not_cached(client: TestClient) -> None:
    """A shared cache must never keep private data."""
    assert client.get("/api/v1/health").headers["cache-control"] == "no-store"


def test_hsts_is_sent_over_https_only() -> None:
    """On a plain HTTP LAN install, HSTS would be ignored at best."""
    with TestClient(create_app(), base_url="https://testserver") as secure:
        assert "strict-transport-security" in secure.get("/api/v1/health").headers
    with TestClient(create_app()) as plain:
        assert "strict-transport-security" not in plain.get("/api/v1/health").headers


@pytest.mark.parametrize(
    ("path", "logged"),
    [
        ("/s/9f8e7d", "/s/[token]"),
        ("/s/9f8e7d/download/part.stl", "/s/[token]"),
        ("/s/assets/main.js", "/s/assets/main.js"),
        ("/api/v1/health", "/api/v1/health"),
    ],
)
def test_share_tokens_are_removed_from_logged_paths(path: str, logged: str) -> None:
    """A token in a log file is a working link for whoever reads the log."""
    assert loggable_path(path) == logged


def test_the_request_log_holds_no_personal_data(web_client: TestClient) -> None:
    """No client address, query string or token reaches the log."""
    with structlog.testing.capture_logs() as logs:
        web_client.get("/s/9f8e7d?name=alice", headers={"User-Agent": "Phone"})
    [entry] = [log for log in logs if log["event"] == "request"]
    assert set(entry) == {"event", "log_level", "method", "path", "status", "duration_ms"}
    assert entry["path"] == "/s/[token]"
