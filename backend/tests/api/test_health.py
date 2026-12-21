"""Health route."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session


def test_health_answers_ok_and_nothing_else(client: TestClient) -> None:
    """The route is open to anyone, so it must not disclose the version or any detail."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_answers_head_requests(client: TestClient) -> None:
    """Many uptime monitors only send HEAD."""
    response = client.head("/api/v1/health")
    assert response.status_code == 200
    assert response.content == b""


def test_health_reports_an_unreachable_database(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dead database gives a 503 whose body does not leak the cause."""

    def fail(*_args: object, **_kwargs: object) -> None:
        raise OperationalError("SELECT 1", {}, Exception("disk I/O error on /data"))

    monkeypatch.setattr(Session, "execute", fail)
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["code"] == "unavailable"
    assert "/data" not in response.text
