"""Files that say less since an update had them read again (services/losses.py)."""

from typing import Any

import pytest
import structlog
from conftest import Browser
from library import add_version, folder, new_project, reload
from metadata.test_readers import _bambu
from sqlalchemy import select, update

from slicebook.core.database import open_database
from slicebook.models import Analysis, FileVersion
from slicebook.services import analysis, losses

SAID = "a file says less than it did"
NOTHING: dict[str, Any] = {"pending": 0, "files": [], "more": 0}


@pytest.fixture(autouse=True)
def _alone(admin: Browser) -> None:
    """The tests read the files themselves: the reader of the application would take them first."""
    for reader in list(analysis._readers):
        reader.stop()


@pytest.fixture
def project(admin: Browser) -> dict[str, Any]:
    """Two sliced files, of which only the first plate has a picture."""
    made = new_project(admin)
    for name in ("one", "two"):
        add_version(admin, made, f"{name}.gcode.3mf", _bambu())
    _read_all()
    return made


def _read_all() -> None:
    with open_database() as db:
        while analysis.read_next(db):
            pass


def _update(*names: str, **said: object) -> None:
    """As an update does. The version before it had found more in some files."""
    with open_database() as db:
        for version in db.scalars(select(FileVersion)):
            details = dict(version.details or {})
            if version.filename.removeprefix("v001_") in names:
                version.details = {**details, **said}
        db.execute(update(FileVersion).values(analysis=Analysis.PENDING))
        db.commit()


def _pictured(browser: Browser, project: dict[str, Any]) -> list[dict[str, Any]]:
    """The plates of a file, when both had a picture."""
    plates = reload(browser, project)["files"][0]["versions"][0]["details"]["plates"]
    return [{**plate, "picture": True} for plate in plates]


def _said(logs: list[Any]) -> list[Any]:
    return [one for one in logs if one["event"] == SAID]


def _losses(browser: Browser) -> dict[str, Any]:
    return browser.send("GET", "/library/losses").json()


def _lost(browser: Browser) -> dict[str, list[tuple[str, int | None]]]:
    return {
        one["file"]: [(loss["what"], loss["plate"]) for loss in one["lost"]]
        for one in _losses(browser)["files"]
    }


def test_a_file_that_says_as_much_is_not_listed(admin: Browser, project: dict[str, Any]) -> None:
    """How many are still to be read is known meanwhile."""
    assert _losses(admin) == NOTHING
    _update()
    assert _losses(admin) == {**NOTHING, "pending": 2}
    _read_all()
    assert _losses(admin) == NOTHING


def test_a_file_that_says_less_is_listed(admin: Browser, project: dict[str, Any]) -> None:
    """Until it says it again, whatever the number of updates in between. The logs name no file."""
    _update("two.gcode.3mf", plates=_pictured(admin, project), printer="Mine", material="PLA")
    with structlog.testing.capture_logs() as logs:
        _read_all()
    file = next(one for one in reload(admin, project)["files"] if one["name"] == "two.gcode.3mf")
    expected = {
        "project_id": project["id"],
        "project": "Desk lamp",
        "file_id": file["id"],
        "file": "two.gcode.3mf",
        "number": 1,
        "lost": [{"what": "others", "plate": None}, {"what": "picture", "plate": 2}],
    }
    assert _losses(admin) == {**NOTHING, "files": [expected]}
    about = {"kind": ".gcode.3mf", "lost": "material picture:2"}
    assert _said(logs) == [{"event": SAID, "log_level": "warning", **about}]

    # The next update finds no more than this one, and says it once.
    _update()
    with structlog.testing.capture_logs() as logs:
        _read_all()
    assert _losses(admin)["files"] == [expected]
    assert not _said(logs)

    # What a later version finds again is not missing any more.
    with open_database() as db:
        db.execute(update(FileVersion).values(lost=[["grams", 1]]))
        db.commit()
    _update()
    _read_all()
    assert _losses(admin) == NOTHING


def test_a_file_that_is_not_read_any_more(admin: Browser, project: dict[str, Any]) -> None:
    """It still shows what it said. Once it can be read, it leaves the list."""
    place = folder(project) / "one.gcode.3mf" / "v001_one.gcode.3mf"
    content = place.read_bytes()
    before = reload(admin, project)["files"][0]["versions"][0]["details"]
    place.write_bytes(b"not a file of a slicer")
    _update()
    _read_all()
    assert _lost(admin) == {"one.gcode.3mf": [("reading", None)]}
    assert reload(admin, project)["files"][0]["versions"][0]["details"] == before

    place.write_bytes(content)
    answer = admin.send("POST", "/library/losses")
    assert (answer.status_code, answer.json()["pending"]) == (202, 1)
    assert _lost(admin) == {"one.gcode.3mf": [("reading", None)]}
    _read_all()
    assert _losses(admin) == NOTHING


def test_a_file_that_is_gone_is_for_the_check_of_the_library(
    admin: Browser, project: dict[str, Any]
) -> None:
    """Slicebook reads it as well as before."""
    (folder(project) / "one.gcode.3mf" / "v001_one.gcode.3mf").unlink()
    _update()
    _read_all()
    assert _losses(admin) == NOTHING
    versions = [file["versions"][0] for file in reload(admin, project)["files"]]
    assert [version["analysis"] for version in versions] == ["done", "done"]
    assert versions[0]["details"]


def test_the_list_can_be_emptied(admin: Browser, project: dict[str, Any]) -> None:
    """What is not there any more is then what everyone knows of the file."""
    _update("one.gcode.3mf", material="PLA")
    _read_all()
    assert _lost(admin) == {"one.gcode.3mf": [("others", None)]}
    assert admin.send("DELETE", "/library/losses").json() == NOTHING
    _update()
    _read_all()
    assert _losses(admin) == NOTHING


def test_a_long_list_is_cut(
    admin: Browser, project: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reader that breaks may do so on every file. What was deleted since is not in it."""
    monkeypatch.setattr(losses, "_MOST", 1)
    _update("one.gcode.3mf", "two.gcode.3mf", material="PLA", mass=12, printer=None)
    _read_all()
    found = _losses(admin)
    assert ([one["file"] for one in found["files"]], found["more"]) == (["one.gcode.3mf"], 1)
    # Two things of the same kind are said once.
    assert found["files"][0]["lost"] == [{"what": "others", "plate": None}]
    first = reload(admin, project)["files"][0]
    admin.send("DELETE", f"/projects/{project['id']}/files/{first['id']}")
    assert (list(_lost(admin)), _losses(admin)["more"]) == (["two.gcode.3mf"], 0)


def test_nobody_else_learns_of_it(admin: Browser, project: dict[str, Any]) -> None:
    """It is about Slicebook, and not about the project: neither its page nor its folder has it."""
    _update("one.gcode.3mf", material="PLA")
    _read_all()
    assert "lost" not in reload(admin, project)["files"][0]["versions"][0]
    assert '"lost"' not in (folder(project) / "_slicebook.json").read_text(encoding="utf-8")
