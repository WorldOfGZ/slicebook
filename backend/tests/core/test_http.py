"""Client address, security headers and request log."""

from ipaddress import ip_network

import pytest
import structlog
from fastapi.testclient import TestClient

from slicebook.core.config import get_settings
from slicebook.core.http import loggable_path, real_address, trust_proxies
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


def test_hsts_is_left_to_the_proxy() -> None:
    """It would cut the plain HTTP services of the same machine, whatever their port."""
    for address in ("https://testserver", "http://testserver"):
        with TestClient(create_app(), base_url=address) as client:
            assert "strict-transport-security" not in client.get("/api/v1/health").headers


@pytest.mark.parametrize(
    ("path", "logged"),
    [
        ("/s/9f8e7d", "/s/[token]"),
        ("/s/9f8e7d/download/part.stl", "/s/[token]"),
        ("/s/assets/main.js", "/s/assets/main.js"),
        ("/s/send/api/files/local", "/s/send/api/files/local"),
        ("/s/sender", "/s/[token]"),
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


@pytest.mark.parametrize(
    ("peer", "forwarded", "expected"),
    [
        ("203.0.113.7", "", "203.0.113.7"),
        # Anyone can send the header: it only counts when it comes from a trusted proxy.
        ("203.0.113.7", "1.2.3.4", "203.0.113.7"),
        ("172.18.0.1", "203.0.113.7", "203.0.113.7"),
        ("::ffff:172.18.0.1", "203.0.113.7", "203.0.113.7"),
        # The client made the first one up. The nearest proxy added the last one.
        ("172.18.0.1", "1.2.3.4, 203.0.113.7", "203.0.113.7"),
        ("172.18.0.1", "203.0.113.7, 172.18.0.9", "203.0.113.7"),
        ("172.18.0.1", "2001:db8::1", "2001:db8::1"),
        ("172.18.0.1", "not an address", "172.18.0.1"),
        ("172.18.0.1", "", "172.18.0.1"),
        ("testclient", "203.0.113.7", None),
    ],
)
def test_the_address_of_the_client(peer: str, forwarded: str, expected: str | None) -> None:
    """Read from the end of X-Forwarded-For, as far as the trusted proxies go."""
    trust_proxies([ip_network("172.18.0.0/16")])
    assert real_address(peer, forwarded) == expected


def test_a_proxy_with_https_needs_no_setting(client: TestClient) -> None:
    """The scheme is believed from anyone: lying only affects the sender."""
    code = get_settings().setup_code_path.read_text(encoding="ascii")
    body = {"code": code, "username": "owner", "password": "correct horse battery"}
    assert client.post("/api/v1/setup", json=body).status_code == 201
    # In this order: a browser never sends back a secure cookie without HTTPS.
    for sent, secure in (("http", False), ("https, http", True)):
        account = {name: body[name] for name in ("username", "password")}
        proto = {"X-Forwarded-Proto": sent}
        answer = client.post("/api/v1/session", json=account, headers=proto)
        assert ("; Secure" in answer.headers["set-cookie"]) is secure


def test_health_checks_only_show_in_the_log_when_they_fail(client: TestClient) -> None:
    """One line every thirty seconds would hide the setup code."""
    with structlog.testing.capture_logs() as logs:
        client.get("/api/v1/health")
        client.post("/api/v1/health")
    assert [log["status"] for log in logs if log["event"] == "request"] == [405]


def test_a_request_with_two_lengths_is_refused(client: TestClient) -> None:
    """A proxy and the server could disagree on where it ends, and on what comes next."""
    both = {"Content-Length": "4", "Transfer-Encoding": "chunked"}
    answer = client.post("/api/v1/session", content=b"{}  ", headers=both)
    assert (answer.status_code, answer.headers["connection"]) == (400, "close")
