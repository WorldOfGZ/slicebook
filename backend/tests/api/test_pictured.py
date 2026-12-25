"""Prints that are recognised by the picture of their plate, from a printer of Bambu Lab."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from api.test_printers import (
    _dump,
    _live,
    _look,
    _memory,
    _offers,
    _read,
    forget_printers,
    start_again,
)
from conftest import Browser
from integrations.bambulab import CODE, SERIAL, FakeBambu, fake_bambu
from integrations.moonraker import fake_printer
from library import add_version, archive, new_project, reload
from metadata.test_readers import BAMBU, MODEL, PARTS, png
from sqlalchemy import select

from slicebook.core.database import open_database
from slicebook.models import Printer

__all__ = ["forget_printers"]

DIGEST = b"0123456789ABCDEF0123456789ABCDEF"
TWIN = "0309AB000000002"


@pytest.fixture
def mini(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeBambu]:
    """A pretend printer."""
    with fake_bambu(monkeypatch, tmp_path) as fake:
        yield fake
        # It waits for everyone to leave.
        start_again()


def _add(admin: Browser, **settings: str) -> dict[str, Any]:
    body = {
        "kind": "bambulab",
        "name": "A1 mini",
        "settings": {"host": "127.0.0.1", "code": CODE, **settings},
    }
    answer = admin.send("POST", "/printers", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def _pictures(size: int = 200, above: int = 100) -> dict[str, bytes]:
    return {
        "Metadata/plate_1.png": png((size, size)),
        "Metadata/pick_1.png": png((above, above)),
    }


def _project(**more: bytes) -> bytes:
    """What people save: the object and its pictures, without any G-code."""
    parts = {"3D/3dmodel.model": MODEL, "Metadata/model_settings.config": PARTS}
    return archive(**{name: text.encode() for name, text in parts.items()}, **more)


def _sent(**more: bytes) -> bytes:
    """What Bambu Studio sends of it: the same pictures, a G-code, and no object."""
    return archive(**more, **{"Metadata/plate_1.gcode": BAMBU.encode() + b"G1 X10\n" * 9})


def _saved(admin: Browser, project: str, file: str, content: bytes) -> dict[str, Any]:
    made = new_project(admin, project)
    add_version(admin, made, file, content)
    return _read(admin, made)


def test_the_same_picture_tells_the_project(admin: Browser, mini: FakeBambu) -> None:
    """Its name says nothing: half of the objects of the world are a cube."""
    name = "Test of the first layer"
    project = _saved(admin, name, "Cube.3mf", _project(**_pictures()))
    # What the pictures look like stays on the server.
    assert "draw" not in str(project["files"][0]["versions"][0]["details"])
    assert _add(admin)["problem"] is None
    mini.hold("Cube", _sent(**_pictures()))
    mini.start(mc_percent=50)
    _look()
    live = _live(admin)
    assert (live["name"], live["activity"], live["progress"], live["left"]) == (
        "A1 mini",
        "printing",
        0.5,
        600,
    )
    job = live["job"]
    assert (job["project"], job["file_name"], job["plate"]) == (name, "Cube.3mf", 1)
    assert (job["sure"], job["clue"]) == (False, "picture")
    mini.say(gcode_state="FINISH")
    _look()
    (offer,) = _offers(admin)
    assert (offer["project"], offer["result"], offer["grams"]) == (name, "success", 4.5)
    assert (offer["sure"], offer["clue"], offer["dated"]) == (False, "picture", True)
    assert [one["material"] for one in offer["filament"]] == ["PLA", "PETG"]
    # Slicebook remembers what it saw, for someone who writes it down by hand. The printer does not.
    (seen,) = _memory(admin, project)["jobs"]
    assert (seen["offer"], seen["plate"]) == (offer["id"], 1)
    start_again()
    _look(5)
    assert len(_offers(admin)) == 1
    assert _memory(admin, project) == {"jobs": [], "away": []}


def test_the_same_gcode_leaves_no_doubt(admin: Browser, mini: FakeBambu) -> None:
    """Someone keeps what was sliced. Another project has the same pictures."""
    sums = {"Metadata/plate_1.gcode.md5": DIGEST}
    _saved(admin, "Clip", "clip.gcode.3mf", _sent(**_pictures(), **sums))
    other = {"Metadata/plate_1.gcode.md5": DIGEST[::-1]}
    _saved(admin, "Another", "another.gcode.3mf", _sent(**_pictures(), **other))
    _add(admin)
    mini.hold("Something else", _sent(**_pictures(), **sums))
    mini.start("Something else")
    _look()
    job = _live(admin)["job"]
    assert (job["project"], job["plate"], job["sure"], job["clue"]) == ("Clip", 1, True, None)


def test_the_picture_that_is_the_most_alike(admin: Browser, mini: FakeBambu) -> None:
    """From above, many plates look the same. A name decides between two that are."""
    low = _saved(admin, "Low", "low.3mf", _project(**_pictures(size=210)))
    high = _saved(admin, "High", "high.3mf", _project(**_pictures(size=220)))
    printer = _add(admin)
    mini.hold("Plate", _sent(**_pictures(size=220)))
    mini.start("Plate")
    _look()
    assert _live(admin)["job"]["project"] == "High"
    # Nothing tells them apart: people choose.
    mini.hold("Print", _sent(**_pictures(size=230)))
    mini.start("Print", "1618")
    _look()
    assert _live(admin)["job"] is None
    fits = admin.send("GET", f"/printers/{printer['id']}/fits").json()
    assert {one["project_id"] for one in fits} == {low["id"], high["id"]}
    mini.hold("Low", _sent(**_pictures(size=230)))
    mini.start("Low", "1619")
    _look()
    job = _live(admin)["job"]
    assert (job["project"], job["clue"]) == ("Low", "picture")


def test_the_version_that_was_printed(admin: Browser, mini: FakeBambu) -> None:
    """Not always the last one."""
    project = new_project(admin, "Vase")
    first = add_version(admin, project, "vase.3mf", _project(**_pictures(size=210))).json()
    _read(admin, project)
    content = _project(**_pictures(size=220, above=110))
    answer = add_version(admin, project, "vase.3mf", content)
    assert answer.status_code == 201, answer.text
    assert len(_settled(admin, project)["files"][0]["versions"]) == 2
    _add(admin)
    mini.hold("Print", _sent(**_pictures(size=210)))
    mini.start("Print")
    _look()
    assert _live(admin)["job"]["version"] == {"file_id": first["id"], "number": 1}


def _settled(admin: Browser, project: dict[str, Any]) -> dict[str, Any]:
    """Once every version is read."""
    for _ in range(400):
        found = reload(admin, project)
        versions = [one for file in found["files"] for one in file["versions"]]
        if all(one["analysis"] != "pending" for one in versions):
            return found
    raise AssertionError("never read")


def test_what_ended_while_slicebook_was_away_has_no_date(admin: Browser, mini: FakeBambu) -> None:
    """The printer still shows it, and does not say when it ended: people type it."""
    name = "Test of the first layer"
    project = _saved(admin, name, "Cube.3mf", _project(**_pictures()))
    _add(admin)
    start_again()
    mini.hold("Cube", _sent(**_pictures()))
    mini.report |= {"gcode_state": "FINISH", "subtask_name": "Cube.3mf", "task_id": "0"}
    _look(4)
    (offer,) = _offers(admin)
    assert (offer["project"], offer["clue"]) == (name, "picture")
    assert (offer["dated"], offer["seconds"], offer["grams"]) == (False, None, 4.5)
    # Nobody could tell it from one that is written down already.
    assert _memory(admin, project) == {"jobs": [], "away": []}
    # What the printer calls its prints is not kept: this one could be about anything.
    start_again()
    mini.hold("gift for my sister", _sent())
    mini.report |= {"subtask_name": "gift for my sister.3mf"}
    _look(4)
    assert len(_offers(admin)) == 1
    assert "gift" not in _dump()


def test_a_printer_of_bambu_lab_is_set_up(admin: Browser, mini: FakeBambu) -> None:
    """Its code is needed, never shown again, and stays when the box gives it another address."""
    printer = _add(admin)
    host, code = printer["fields"]
    assert (host["kind"], host["value"], host["required"]) == ("text", "127.0.0.1", True)
    assert (code["kind"], code["value"], code["required"], code["known"]) == (
        "secret",
        None,
        True,
        True,
    )
    assert CODE not in _dump()
    path = f"/printers/{printer['id']}"
    moved = admin.send("PUT", path, {"name": "Mini", "settings": {"host": "localhost"}}).json()
    assert (moved["fields"][1]["known"], moved["problem"]) == (True, None)
    wrong = admin.send("PUT", path, {"name": "Mini", "settings": {"code": "87654321"}}).json()
    assert wrong["problem"] == "refused"
    for settings in ({"code": ""}, {"host": "http://127.0.0.1"}):
        answer = admin.send("PUT", path, {"name": "Mini", "settings": settings})
        assert answer.status_code == 422
    alone = {"kind": "bambulab", "name": "x", "settings": {"host": "127.0.0.1"}}
    assert admin.send("POST", "/printers", alone).status_code == 422
    # The line is not left open when nobody needs it any more.
    admin.send("PUT", path, {"name": "Mini", "settings": {"code": CODE}})
    assert len(mini.guests) == 1
    assert admin.send("DELETE", path).status_code == 204
    assert mini.gone()


def _problem(admin: Browser) -> str | None:
    """What the settings say of the only printer, after a look."""
    _look()
    (printer,) = admin.send("GET", "/printers/setup").json()["printers"]
    return printer["problem"]


def test_the_code_stays_with_the_printer_that_took_it(
    admin: Browser, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Another one at its address does not get it, until someone types it again."""
    with fake_bambu(monkeypatch, tmp_path) as first:
        printer = _add(admin)
        path = f"/printers/{printer['id']}"
        assert (printer["problem"], first.codes) == (None, [CODE])
        # Its serial number leads to who bought it.
        assert SERIAL not in _dump()
        # The same one, after a restart and at another address.
        start_again()
        moved = admin.send("PUT", path, {"name": "Mini", "settings": {"host": "localhost"}})
        assert moved.json()["problem"] is None
        start_again()
    with fake_bambu(monkeypatch, tmp_path, TWIN) as second:
        assert _problem(admin) == "another"
        for settings in ({"host": "127.0.0.1"}, {"host": "localhost", "code": None}):
            answer = admin.send("PUT", path, {"name": "Mini", "settings": settings})
            assert answer.json()["problem"] == "another"
        assert (second.codes, second.wanted) == ([], [])
        # Someone replaced it: the same code, typed again, is for this one.
        typed = admin.send("PUT", path, {"name": "Mini", "settings": {"code": CODE}})
        assert (typed.json()["problem"], second.codes) == (None, [CODE])
        start_again()
    with fake_bambu(monkeypatch, tmp_path) as first:
        assert (_problem(admin), first.codes) == ("another", [])
        start_again()


def test_a_printer_that_refuses_the_code_is_not_the_right_one_yet(
    admin: Browser, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The address was maybe the one of a neighbour."""
    with fake_bambu(monkeypatch, tmp_path, TWIN) as neighbour:
        neighbour.code = "87654321"
        assert _add(admin)["problem"] == "refused"
        start_again()
    with fake_bambu(monkeypatch, tmp_path):
        assert _problem(admin) is None
        start_again()


def test_a_printer_that_becomes_another_kind(admin: Browser, mini: FakeBambu) -> None:
    """Nothing is kept of the one that was there."""
    printer = _add(admin)
    with fake_printer() as klipper:
        body = {"kind": "moonraker", "name": "U1", "settings": {"address": klipper.address}}
        changed = admin.send("PUT", f"/printers/{printer['id']}", body).json()
        assert (changed["kind"], changed["problem"]) == ("moonraker", None)
        with open_database() as db:
            assert db.scalars(select(Printer.identity)).all() == [None]
        start_again()
    assert mini.gone()
