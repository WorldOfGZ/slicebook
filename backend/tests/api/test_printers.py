"""Printers: read, never commanded, and discreet about what is not in a project."""

import hashlib
import time
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any

import pytest
from conftest import Browser
from fastapi.testclient import TestClient
from integrations.moonraker import FakePrinter, fake_printer
from library import CUBE, add_version, new_project, reload
from metadata.test_readers import _bambu
from sqlalchemy import select, update

from slicebook.core.database import open_database
from slicebook.main import create_app
from slicebook.models import Offer, Printer
from slicebook.models.base import utc_now
from slicebook.services import printers, upkeep
from slicebook.services.recognition import core

SECRET = "s3cret-word"


@pytest.fixture(autouse=True)
def forget_printers(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """What printers do lives as long as the application. The tests look when they want to."""
    monkeypatch.setattr(printers, "wake", lambda: None)
    printers._watched.clear()
    yield
    printers._watched.clear()


@pytest.fixture
def u1() -> Iterator[FakePrinter]:
    """A pretend printer."""
    with fake_printer() as fake:
        yield fake


def _add(admin: Browser, fake: FakePrinter, **settings: str) -> dict[str, Any]:
    body = {
        "kind": "moonraker",
        "name": "U1",
        "settings": {"address": fake.address, **settings},
    }
    answer = admin.send("POST", "/printers", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def _look(times: int = 1) -> None:
    with open_database() as db:
        for _ in range(times):
            for printer in printers.linked(db):
                printers.look(db, printer)


def _end(fake: FakePrinter, status: str = "completed", **more: float) -> None:
    fake.end(status, at=time.time(), **more)
    _look()


def _offers(browser: Browser) -> list[dict[str, Any]]:
    return browser.send("GET", "/offers").json()


def _read(browser: Browser, project: dict[str, Any]) -> dict[str, Any]:
    for _ in range(400):
        found = reload(browser, project)
        if found["files"][0]["versions"][0]["analysis"] != "pending":
            return found
        time.sleep(0.05)
    raise AssertionError("never read")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Bouchon valve_PLA_50m13s.gcode", "bouchon valve"),
        ("grille_avant_PLA_3h48m.gcode", "grille avant"),
        ("folder/arm_v2_PETG-CF_1d2h3m.gcode", "arm"),
        ("clip_0.4n_0.2mm_PETG_MK4S_2h3m.gcode", "clip"),
        ("59635.gcode_plate_2.gcode", "59635"),
        ("Temoin couleur box_PLA.gcode", "temoin couleur box"),
        ("arm.stl", "arm"),
        ("Support plateaux U1.3mf", "support plateaux u1"),
        # Words that only look like an addition.
        ("PLA box.gcode", "pla box"),
        ("clip_12.gcode", "clip 12"),
    ],
)
def test_names_without_what_slicers_add(name: str, expected: str) -> None:
    """Names that Orca, Bambu Studio and PrusaSlicer really give."""
    assert core(name) == expected


def test_a_file_of_slicebook_is_recognised(admin: Browser, u1: FakePrinter) -> None:
    """While it prints, then when it ends: someone may write it down, and only then it counts."""
    project = new_project(admin, "Desk lamp")
    content = CUBE + b"; sliced"
    file = add_version(admin, project, "shade.gcode", content).json()
    assert _add(admin, u1)["problem"] is None
    # Another name: the content says it.
    u1.start("something else.gcode", content)
    u1.position = 600
    _look()
    (live,) = admin.send("GET", "/printers").json()
    assert (live["name"], live["activity"], live["progress"], live["left"]) == (
        "U1",
        "printing",
        0.5,
        500,
    )
    job = live["job"]
    assert (job["project"], job["file_name"], job["sure"]) == ("Desk lamp", "shade.gcode", True)
    assert job["version"] == {"file_id": file["id"], "number": 1}
    assert _offers(admin) == []
    _end(u1)
    (offer,) = _offers(admin)
    assert (offer["project"], offer["result"], offer["printer"]) == ("Desk lamp", "success", "U1")
    assert (offer["seconds"], offer["grams"]) == (1234, 15)
    assert offer["filament"][1] == {"material": "PETG", "color": "#f0b010", "grams": 5}
    assert reload(admin, project)["prints"] == []
    # Never twice, also after a restart.
    printers._watched.clear()
    _look(5)
    assert len(_offers(admin)) == 1
    body = {"result": "success", "offer": offer["id"], "version": offer["version"]}
    admin.send("POST", f"/projects/{project['id']}/prints", body)
    assert (_offers(admin), len(reload(admin, project)["prints"])) == ([], 1)


def test_another_job_leaves_no_trace(admin: Browser, u1: FakePrinter) -> None:
    """Neither in what people see, nor in the database."""
    new_project(admin, "Desk lamp")
    _add(admin, u1)
    u1.start("gift for my sister_PLA_1h.gcode")
    _look()
    answer = admin.send("GET", "/printers")
    assert (answer.json()[0]["activity"], answer.json()[0]["job"]) == ("printing", None)
    assert "gift" not in answer.text
    _end(u1)
    assert _offers(admin) == []
    with open_database() as db:
        dump = "\n".join(db.connection().connection.driver_connection.iterdump())  # type: ignore[union-attr]
    assert "gift" not in dump


def test_a_name_tells_the_plate(admin: Browser, u1: FakePrinter) -> None:
    """The G-code of a project that is not kept: the slicer names it after an object."""
    project = new_project(admin, "Mount")
    add_version(admin, project, "plate.gcode.3mf", _bambu())
    found = _read(admin, project)
    objects = found["files"][0]["versions"][0]["details"]["plates"][0]["objects"]
    _add(admin, u1)
    stem = objects[0].removesuffix(".stl")
    u1.start(f"{stem}_PETG_2h36m.gcode")
    _look()
    job = admin.send("GET", "/printers").json()[0]["job"]
    assert (job["project"], job["plate"], job["sure"]) == ("Mount", 1, False)
    # Two projects have it now: nobody can tell.
    add_version(admin, new_project(admin, "Other"), f"{stem}.stl")
    printers._watched.clear()
    _look()
    assert admin.send("GET", "/printers").json()[0]["job"] is None


def test_names_that_nobody_chose_fit_nothing(admin: Browser, u1: FakePrinter) -> None:
    """Every slicer calls something "Assembly"."""
    add_version(admin, new_project(admin), "Assembly.stl")
    _add(admin, u1)
    u1.start("Assembly_PLA_1h.gcode")
    _look()
    assert admin.send("GET", "/printers").json()[0]["job"] is None


def test_what_ended_while_slicebook_was_away(admin: Browser, u1: FakePrinter) -> None:
    """Is proposed at the next start. What came before the printer was added is not."""
    add_version(admin, new_project(admin, "Desk lamp"), "shade.stl")
    u1.start("shade_PLA_1h.gcode")
    u1.end(at=time.time())
    _add(admin, u1)
    assert _offers(admin) == []
    for status in ("completed", "cancelled"):
        u1.start("shade_PLA_1h.gcode")
        u1.end(status, used=200, at=time.time())
    # Too old to remember what it was like.
    u1.start("shade_PLA_1h.gcode")
    u1.end(at=time.time() - 30 * 86400)
    printers._watched.clear()
    _look()
    assert sorted(offer["result"] for offer in _offers(admin)) == ["failed", "success"]
    assert {offer["grams"] for offer in _offers(admin)} == {3}


def test_offers_can_be_declined_and_do_not_last(
    admin: Browser, invite: Callable[..., Browser], u1: FakePrinter
) -> None:
    """By those who may change the project, and by time."""
    add_version(admin, new_project(admin, "Desk lamp"), "shade.stl")
    _add(admin, u1)
    for _ in range(2):
        u1.start("shade_PLA_1h.gcode")
        _look()
        _end(u1)
    first, second = _offers(admin)
    bob = invite("bob")
    assert _offers(bob) == []
    assert bob.send("DELETE", f"/offers/{first['id']}").status_code == 404
    assert admin.send("DELETE", f"/offers/{first['id']}").status_code == 204
    assert [offer["id"] for offer in _offers(admin)] == [second["id"]]
    with open_database() as db:
        db.execute(update(Offer).values(printed_at=utc_now() - timedelta(days=8)))
        db.commit()
        upkeep.run(db)
        assert db.scalars(select(Offer)).all() == []


def test_nothing_is_offered_without_a_journal(admin: Browser, u1: FakePrinter) -> None:
    """Switched off: the printer is still shown."""
    add_version(admin, new_project(admin, "Desk lamp"), "shade.stl")
    settings = admin.send("GET", "/settings").json()["settings"]
    admin.send("PUT", "/settings", {**settings, "print_journal": False})
    _add(admin, u1)
    u1.start("shade_PLA_1h.gcode")
    _look()
    assert admin.send("GET", "/printers").json()[0]["job"]["project"] == "Desk lamp"
    _end(u1)
    admin.send("PUT", "/settings", settings)
    assert _offers(admin) == []


def test_people_only_see_their_projects(
    admin: Browser, invite: Callable[..., Browser], u1: FakePrinter
) -> None:
    """A member learns that the printer is busy. A viewer, often from outside, learns nothing."""
    add_version(admin, new_project(admin, "Surprise"), "shade.stl")
    _add(admin, u1)
    u1.start("shade_PLA_1h.gcode")
    _look()
    answer = invite("bob").send("GET", "/printers")
    assert (answer.json()[0]["activity"], answer.json()[0]["job"]) == ("printing", None)
    assert "Surprise" not in answer.text
    assert invite("eve", role="viewer").send("GET", "/printers").json() == []


def test_printers_are_only_read(admin: Browser, u1: FakePrinter) -> None:
    """Whatever happens, no command leaves."""
    add_version(admin, new_project(admin), "shade.stl")
    _add(admin, u1)
    u1.start("shade_PLA_1h.gcode")
    _look()
    _end(u1)
    assert {method for method, _path in u1.asked} == {"GET"}


def test_printers_are_set_up(
    admin: Browser, invite: Callable[..., Browser], u1: FakePrinter
) -> None:
    """Added, renamed, forgotten. A key is never shown again."""
    setup = admin.send("GET", "/printers/setup").json()
    assert [kind["id"] for kind in setup["kinds"]] == ["moonraker"]
    assert setup["printers"] == []
    assert "moonraker" not in {one["id"] for one in admin.send("GET", "/integrations").json()}
    added = _add(admin, u1, key=SECRET)
    assert SECRET not in str(added)
    assert u1.keys == {SECRET}
    assert admin.send("GET", "/session").json()["features"] == ["printer_source"]
    path = f"/printers/{added['id']}"
    renamed = admin.send("PUT", path, {"name": "The U1"}).json()
    assert (renamed["name"], renamed["fields"][1]["known"]) == ("The U1", True)
    for wrong in ({"name": ""}, {"name": "x", "settings": {"address": "u1"}}):
        assert admin.send("PUT", path, wrong).status_code == 422
    unknown = {"kind": "toaster", "name": "x"}
    assert admin.send("POST", "/printers", unknown).status_code == 404
    bob = invite("bob")
    assert bob.send("GET", "/printers/setup").status_code == 403
    assert bob.send("DELETE", path).status_code == 403
    assert admin.send("DELETE", path).status_code == 204
    assert admin.send("DELETE", path).status_code == 404
    assert admin.send("GET", "/printers").json() == []


def test_one_that_is_switched_off(admin: Browser) -> None:
    """Is away, which is no failure, and comes back by itself."""
    with fake_printer() as fake:
        fake.mood = 503
        assert _add(admin, fake)["problem"] == "not_ready"
        assert admin.send("GET", "/printers").json()[0]["activity"] == "away"
        fake.mood = None
        _look()
        assert admin.send("GET", "/printers").json()[0]["activity"] == "idle"
    _look()
    assert admin.send("GET", "/printers/setup").json()["printers"][0]["problem"] == "unreachable"


def test_the_application_looks_by_itself(
    admin: Browser, u1: FakePrinter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """From the start, and as soon as a printer is added."""
    _add(admin, u1)
    # Adding it looked at once, and that is forgotten: only the thread can look from here.
    printers._watched.clear()
    monkeypatch.undo()

    def seen(count: int) -> bool:
        for _ in range(200):
            found = [one["activity"] for one in admin.send("GET", "/printers").json()]
            if found == ["idle"] * count:
                return True
            time.sleep(0.02)
        return False

    with TestClient(create_app()):
        assert seen(1)
        with open_database() as db:
            settings = {"address": u1.address}
            db.add(Printer(name="Another", integration="moonraker", settings=settings))
            db.commit()
        printers.wake()
        assert seen(2)


def test_digests_are_only_read_when_a_size_fits(admin: Browser, u1: FakePrinter) -> None:
    """A file can be large, and the printer has better things to do."""
    project = new_project(admin)
    content = b"G28\nG1 X1\n"
    version = add_version(admin, project, "a.gcode", content).json()["versions"][0]
    assert version["sha256"] == hashlib.sha256(content).hexdigest()
    _add(admin, u1)
    u1.start("b_PLA_1h.gcode", content + b"more")
    _look()
    assert not [path for _method, path in u1.asked if "/gcodes/" in path]
    u1.start("c_PLA_1h.gcode", b"G29\nG1 X1\n")
    _look()
    assert len([path for _method, path in u1.asked if "/gcodes/" in path]) == 1
    assert admin.send("GET", "/printers").json()[0]["job"] is None
