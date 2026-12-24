"""Delivery of the interface and of the public share page."""

from pathlib import Path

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


def test_answers_say_which_build_the_server_has(web_client: TestClient) -> None:
    """A page that was open during an update knows then that it is the old one."""
    for path in ("/api/v1/health", "/api/v1/projects", "/api/v2/unknown"):
        assert web_client.get(path).headers["x-slicebook-build"] == "index-app.js"
    # The page of visitors is another one.
    for path in ("/s/some-token", "/s/some-token/data"):
        assert web_client.get(path).headers["x-slicebook-build"] == "index-share.js"
    # Pages and scripts are the build itself.
    assert "x-slicebook-build" not in web_client.get("/projects").headers


def test_a_server_without_interface_says_nothing_of_it(client: TestClient) -> None:
    """In development, the interface is somewhere else."""
    assert "x-slicebook-build" not in client.get("/api/v1/health").headers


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
    ("path", "kind"),
    [
        ("/manifest.webmanifest", "application/manifest+json"),
        ("/sw.js", "text/javascript"),
        ("/offline.html", "text/html"),
        ("/icons/icon-192.png", "image/png"),
    ],
)
def test_the_installed_application_follows_updates(
    web_client: TestClient, static_dir: Path, path: str, kind: str
) -> None:
    """Browsers refuse them with another type, and must see the next version of each."""
    built = static_dir / "app" / path[1:]
    built.parent.mkdir(exist_ok=True)
    built.write_bytes(b"built")
    response = web_client.get(path)
    assert response.content == b"built"
    assert response.headers["content-type"].startswith(kind)
    assert response.headers["cache-control"] == "no-cache"


def test_a_shared_file_that_the_browser_did_not_take(web_client: TestClient) -> None:
    """People get a page that tells them, and not an error of the server."""
    files = {"files": ("arm.stl", b"solid arm")}
    response = web_client.post("/shared", files=files, follow_redirects=False)
    assert (response.status_code, response.headers["location"]) == (303, "/?shared")
    assert web_client.get("/shared").status_code == 200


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
