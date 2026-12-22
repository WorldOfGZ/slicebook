"""Who gets in: strangers, browsers, tokens, administrators."""

from collections.abc import Callable

import pytest
from conftest import Browser
from fastapi.testclient import TestClient

OPEN = {
    ("get", "/health"),
    ("get", "/session"),
    ("post", "/session"),
    ("post", "/setup"),
    ("post", "/links/read"),
    ("post", "/links/join"),
    ("post", "/links/password"),
}


def _routes(client: TestClient) -> set[tuple[str, str]]:
    paths = client.get("/api/v1/openapi.json").json()["paths"]
    # What is under /s/ has tests of its own: test_shares.py.
    return {
        (method, path.removeprefix("/api/v1"))
        for path in paths
        for method in paths[path]
        if not path.startswith("/s/")
    }


def test_a_stranger_only_reaches_the_open_routes(client: TestClient) -> None:
    """A new route is closed until it is added to the list above on purpose."""
    routes = _routes(client)
    assert routes >= OPEN
    for method, path in routes - OPEN:
        address = "/api/v1" + path.replace("{", "").replace("}", "")
        response = client.request(method, address, json={})
        assert response.status_code == 401, f"{method} {path}"
        assert response.json()["code"] == "signed_out"


def test_a_change_needs_the_csrf_token(admin: Browser) -> None:
    """The cookie alone could be sent by a page of another site."""
    proof = admin.http.headers.pop("X-CSRF-Token")
    assert admin.send("DELETE", "/me/other-sessions").json()["code"] == "csrf_failed"
    admin.http.headers["X-CSRF-Token"] = "wrong"
    assert admin.send("DELETE", "/me/other-sessions").status_code == 403
    admin.http.headers["X-CSRF-Token"] = proof
    assert admin.send("DELETE", "/me/other-sessions").status_code == 204


def test_a_form_of_another_site_cannot_sign_someone_in(admin: Browser) -> None:
    """Without a session there is no CSRF token: only JSON is read, which a form cannot send."""
    body = '{"username": "owner", "password": "correct horse battery"}'
    headers = {"Content-Type": "text/plain"}
    response = admin.http.post("/api/v1/session", content=body, headers=headers)
    assert response.status_code == 422


@pytest.mark.parametrize("path", ["/users", "/links", "/activity", "/settings"])
def test_only_administrators_run_the_instance(invite: Callable[..., Browser], path: str) -> None:
    """Members and viewers get a refusal, not an empty list."""
    for role in ("member", "viewer"):
        assert invite(role, role).send("GET", path).json()["code"] == "forbidden"


def _with_token(admin: Browser, browser: Callable[..., Browser], scope: str) -> Browser:
    body = {"name": "script", "scope": scope}
    secret = admin.send("POST", "/me/tokens", body).json()["secret"]
    return browser(headers={"Authorization": f"Bearer {secret}"})


def test_a_token_stays_within_its_scope(admin: Browser, browser: Callable[..., Browser]) -> None:
    """Even when its owner is an administrator."""
    reader, writer, manager = (
        _with_token(admin, browser, scope) for scope in ("read", "write", "admin")
    )
    assert reader.send("GET", "/me").json()["username"] == "owner"
    assert reader.send("DELETE", "/session").json()["message"] == "This token can only read"
    assert writer.send("DELETE", "/session").status_code == 204
    assert writer.send("GET", "/users").status_code == 403
    assert manager.send("GET", "/users").status_code == 200


def test_a_token_cannot_open_more_doors(admin: Browser, browser: Callable[..., Browser]) -> None:
    """Passwords, tokens and two-step sign-in are for people."""
    script = _with_token(admin, browser, "admin")
    assert script.send("GET", "/me/tokens").json()["code"] == "forbidden"
    assert script.send("POST", "/me/tokens", {"name": "another"}).status_code == 403


def test_a_wrong_token_is_not_saved_by_the_cookie(admin: Browser) -> None:
    """Otherwise a script with a revoked token would seem to work in a browser."""
    admin.http.headers["Authorization"] = "Bearer sb_revoked"
    assert admin.send("GET", "/me").status_code == 401
