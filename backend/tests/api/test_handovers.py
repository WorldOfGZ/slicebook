"""Files given to a slicer, which has no session."""

from datetime import timedelta
from typing import Any

import pytest
from conftest import Browser
from fastapi.testclient import TestClient
from library import CUBE, add_version, new_project

from slicebook.models.base import utc_now
from slicebook.services import handovers


def _offer(browser: Browser, project: dict[str, Any], file: dict[str, Any], number: int = 1) -> Any:
    path = f"/projects/{project['id']}/files/{file['id']}/versions/{number}/handover"
    return browser.send("POST", path)


def test_a_slicer_fetches_a_version_without_a_session(admin: Browser, client: TestClient) -> None:
    """The name is in plain letters: some slicers read no other."""
    project = new_project(admin)
    file = add_version(admin, project, name="Support mont\u00e9 (\u00e9t\u00e9).stl").json()
    answer = _offer(admin, project, file)
    assert answer.status_code == 201, answer.text
    path = answer.json()["path"]
    assert path.startswith("/s/open/")
    assert path.endswith("/v001_Support_monte_ete.stl")

    client.cookies.clear()
    slicer = client.get(path)
    assert slicer.content == CUBE
    assert (
        slicer.headers["content-disposition"] == 'attachment; filename="v001_Support_monte_ete.stl"'
    )
    assert slicer.headers["cache-control"] == "no-store"
    # OrcaSlicer asks for a range, and Bambu Studio tries again.
    part = client.get(path, headers={"Range": "bytes=0-"})
    assert (part.status_code, part.content) == (206, CUBE)


def test_it_only_lasts_a_few_minutes(
    admin: Browser, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Then it is like an address that never was."""
    project = new_project(admin)
    path = _offer(admin, project, add_version(admin, project).json()).json()["path"]
    unknown = client.get("/s/open/nothing/v001_bracket.stl")
    later = utc_now() + handovers.LASTS + timedelta(seconds=1)
    monkeypatch.setattr(handovers, "utc_now", lambda: later)
    gone = client.get(path)
    assert (gone.status_code, gone.json()) == (404, unknown.json())
    # The next one sweeps those that are over.
    _offer(admin, project, admin.send("GET", f"/projects/{project['id']}").json()["files"][0])
    assert len(handovers._waiting) == 1


def test_it_needs_the_rights_of_who_asked(admin: Browser, client: TestClient, invite: Any) -> None:
    """Those of now, not of when it was asked."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    guest = invite("guest")
    assert _offer(guest, project, file).status_code == 404
    account = guest.send("GET", "/me").json()["id"]
    members = f"/projects/{project['id']}/members"
    added = admin.send("PUT", members, {"username": "guest", "role": "viewer"})
    assert added.status_code < 300, added.text
    path = _offer(guest, project, file).json()["path"]
    assert client.get(path).status_code == 200
    admin.send("DELETE", f"{members}/{account}")
    assert client.get(path).status_code == 404


def test_a_script_cannot_fill_the_memory(admin: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    """The oldest ones go first."""
    monkeypatch.setattr(handovers, "_MOST", 2)
    project = new_project(admin)
    file = add_version(admin, project).json()
    paths = [_offer(admin, project, file).json()["path"] for _ in range(3)]
    assert [admin.http.get(path).status_code for path in paths] == [404, 200, 200]
