"""Delivery of the interface and of the public share page."""

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("path", ["/", "/projects", "/projects/42/files", "/%00"])
def test_interface_routes_get_the_interface(web_client: TestClient, path: str) -> None:
    """The router runs in the browser, so every page address returns the same document."""
    response = web_client.get(path)
    assert response.status_code == 200
    assert "<title>app</title>" in response.text
    assert response.headers["cache-control"] == "no-cache"


def test_pages_answer_head_requests(web_client: TestClient) -> None:
    """Monitors and link checkers get the same status as a browser, without the body."""
    assert web_client.head("/").status_code == 200
    assert web_client.head("/s/some-token").status_code == 404


@pytest.mark.parametrize("path", ["/s/", "/s/some-token", "/s/some-token/file.stl"])
def test_an_unknown_share_link_is_not_found(web_client: TestClient, path: str) -> None:
    """The visitor gets the public page, never the interface, with a 404."""
    response = web_client.get(path)
    assert response.status_code == 404
    assert "<title>share</title>" in response.text


def test_share_assets_live_under_the_public_prefix(web_client: TestClient) -> None:
    """A proxy that only opens /s/ must still deliver the public page's scripts."""
    response = web_client.get("/s/assets/main-abc123.js")
    assert response.status_code == 200
    assert response.text == "// share"
    assert "immutable" in response.headers["cache-control"]


@pytest.mark.parametrize("prefix", ["/assets/", "/s/assets/"])
def test_only_the_reader_of_objects_may_compile_a_program(
    web_client: TestClient, prefix: str
) -> None:
    """The one that makes light copies. Neither a page nor another script gets the right."""
    policy = web_client.get(f"{prefix}reader.worker-abc123.js").headers["content-security-policy"]
    assert "script-src 'self' 'wasm-unsafe-eval';" in policy
    for path in ("/", f"{prefix}main-abc123.js", "/s/some-token"):
        assert "unsafe" not in web_client.get(path).headers["content-security-policy"]


@pytest.mark.parametrize(
    ("path", "content"), [("/favicon.svg", "<svg/>"), ("/licenses/font.txt", "OFL")]
)
def test_built_files_are_served(web_client: TestClient, path: str, content: str) -> None:
    """Icons sit next to index.html, and the font licence must stay readable."""
    response = web_client.get(path)
    assert response.status_code == 200
    assert response.text == content


@pytest.mark.parametrize(
    "path",
    [
        "/missing.js",
        "/assets/missing.js",
        "/api",
        "/api/v2/health",
        "/%2e%2e/secret.txt",
        "/licenses/%2e%2e/%2e%2e/secret.txt",
    ],
)
def test_missing_files_are_not_replaced_by_the_interface(web_client: TestClient, path: str) -> None:
    """Returning HTML for a missing script or API route hides the real problem."""
    response = web_client.get(path)
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
