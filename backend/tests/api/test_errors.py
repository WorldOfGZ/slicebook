"""Error envelope."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from slicebook.api.errors import install_error_handlers


class _Login(BaseModel):
    password: int


@pytest.fixture
def failing_client() -> TestClient:
    app = FastAPI()
    install_error_handlers(app)

    @app.post("/login")
    def login(body: _Login) -> None:
        raise RuntimeError(f"secret detail {body.password}")

    return TestClient(app, raise_server_exceptions=False)


def test_a_rejected_value_is_never_repeated_back(failing_client: TestClient) -> None:
    """FastAPI echoes the input by default, which would send a password back."""
    response = failing_client.post("/login", json={"password": "hunter2"})
    assert response.status_code == 422
    assert "hunter2" not in response.text
    assert response.json()["code"] == "invalid_request"
    assert response.json()["fields"] == [{"field": "body.password", "reason": "int_parsing"}]


def test_an_unexpected_failure_hides_its_cause(failing_client: TestClient) -> None:
    """The client gets a generic error, and the detail only goes to the log."""
    response = failing_client.post("/login", json={"password": 1})
    assert response.status_code == 500
    assert response.json() == {"code": "internal", "message": "Internal error", "fields": []}


def test_unknown_routes_and_methods_use_the_same_body(client: TestClient) -> None:
    """Framework errors go through the envelope too."""
    assert client.get("/api/v1/nope").json()["code"] == "not_found"
    refused = client.post("/api/v1/health")
    assert refused.status_code == 405
    assert refused.json()["code"] == "method_not_allowed"
