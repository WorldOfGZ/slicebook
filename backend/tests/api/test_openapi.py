"""Published API description."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

COMMITTED = Path(__file__).resolve().parents[3] / "docs" / "openapi.json"


def test_the_committed_description_is_up_to_date(client: TestClient) -> None:
    """docs/openapi.json feeds the frontend's types. Refresh: scripts/export_openapi.py."""
    assert client.get("/api/v1/openapi.json").json() == json.loads(
        COMMITTED.read_text(encoding="utf-8")
    )


def test_documentation_pages_that_load_a_cdn_are_off(client: TestClient) -> None:
    """Swagger UI and ReDoc fetch their scripts from third parties."""
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
