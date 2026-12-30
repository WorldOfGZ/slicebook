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
from library import CUBE, add_version, new_project, plate_of, reload
from metadata.test_readers import _bambu
from sqlalchemy import select, update

from slicebook.core.database import open_database
from slicebook.integrations.contract import Finished
from slicebook.main import create_app
from slicebook.models import FileVersion, Offer, Printer
from slicebook.models.base import utc_now
from slicebook.services import printers, upkeep
from slicebook.services.recognition import core

SECRET = "s3cret-word"
PETG = {"material": "PETG", "color": "#f0b010", "grams": 5}


@pytest.fixture(autouse=True)
def forget_printers(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """What printers do lives as long as the application. The tests look when they want to."""
    monkeypatch.setattr(printers, "wake", lambda: None)
    start_again()
    yield
    start_again()


def start_again() -> None:
    """Forget what printers said, as when the application starts again."""
    for watched in printers._watched.values():
        watched.source.close()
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


def _dump() -> str:
    """Everything that the database holds."""
    with open_database() as db:
        return "\n".join(db.connection().connection.driver_connection.iterdump())  # type: ignore[union-attr]


def _live(browser: Browser) -> dict[str, Any]:
    return browser.send("GET", "/printers").json()[0]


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
    assert offer["filament"][1] == {**PETG, "brand": None, "loaded": False}
    assert reload(admin, project)["prints"] == []
    # Never twice, also after a restart.
    start_again()
    _look(5)
    assert len(_offers(admin)) == 1
    body = {"result": "success", "offer": offer["id"], "version": offer["version"]}
    admin.send("POST", f"/projects/{project['id']}/prints", body)
    assert (_offers(admin), len(reload(admin, project)["prints"])) == ([], 1)


def test_another_job_leaves_no_trace(
    admin: Browser, invite: Callable[..., Browser], u1: FakePrinter
) -> None:
    """Neither in what people see, nor in the database."""
    new_project(admin, "Desk lamp")
    _add(admin, u1)
    u1.start("gift for my sister_PLA_1h.gcode")
    _look()
    # An administrator sees its name, for as long as it prints. Nobody else does.
    job = _live(admin)
    assert (job["activity"], job["job"], job["unknown"]) == ("printing", None, True)
    assert job["file"] == "gift for my sister_PLA_1h.gcode"
    answer = invite("bob").send("GET", "/printers")
    assert (answer.json()[0]["unknown"], answer.json()[0]["file"]) == (True, None)
    assert "gift" not in answer.text
    _end(u1)
    assert _offers(admin) == []
    assert "gift" not in _dump()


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
    start_again()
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
    start_again()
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
    # It is known, so there is nothing to choose: the project of someone else keeps its print.
    assert (answer.json()[0]["unknown"], answer.json()[0]["file"]) == (False, None)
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
    assert [kind["id"] for kind in setup["kinds"]] == ["bambulab", "moonraker"]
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
    start_again()
    monkeypatch.undo()
    # The one of the other application would read a database that this one closes.
    for watcher in list(printers._watchers):
        watcher.stop()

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


def _claim(
    browser: Browser, project: dict[str, Any], file: dict[str, Any], **more: object
) -> tuple[int, str]:
    """Say that the job under way comes from a file. Returns the status, and the code if refused."""
    printer = _live(browser)["id"]
    body = {
        "project_id": project["id"],
        "version": {"file_id": file["id"], "number": 1},
        **more,
    }
    answer = browser.send("PUT", f"/printers/{printer}/job", body)
    return answer.status_code, "" if answer.status_code == 204 else answer.json()["code"]


def test_a_file_that_is_added_while_it_prints_is_recognised(
    admin: Browser, u1: FakePrinter
) -> None:
    """A moment later, and without reading the file of the printer again and again."""
    project = new_project(admin, "Mug")
    # The same size as the job, and something else: only the content can tell.
    add_version(admin, project, "other.gcode", b"G29\nG1 X1\n")
    _add(admin, u1)
    u1.start("red mug_PLA_3h1m.gcode", b"G28\nG1 X1\n")
    _look(13)
    assert _live(admin)["job"] is None
    assert len([path for _method, path in u1.asked if "/gcodes/" in path]) == 1
    add_version(admin, project, "red mug.stl")
    _look(6)
    job = _live(admin)
    assert (job["job"]["project"], job["job"]["file_name"]) == ("Mug", "red mug.stl")
    assert (job["unknown"], job["file"]) == (False, None)


def test_the_very_file_wins_over_a_name(admin: Browser, u1: FakePrinter) -> None:
    """A sliced file and the object that it was made from have the same name."""
    project = new_project(admin, "Mug")
    content = b"G28\nG1 X1\n"
    add_version(admin, project, "red mug_PLA_3h1m.gcode", content)
    add_version(admin, project, "red mug.stl")
    _add(admin, u1)
    # Sliced again since: as long, and not the same.
    u1.start("red mug_PLA_3h1m.gcode", content[::-1])
    _look()
    job = _live(admin)["job"]
    assert (job["file_name"], job["sure"]) == ("red mug_PLA_3h1m.gcode", False)


def test_someone_says_where_a_job_comes_from(admin: Browser, u1: FakePrinter) -> None:
    """When two projects fit. It holds until this job ends, also after a restart."""
    one, two = new_project(admin, "One"), new_project(admin, "Two")
    add_version(admin, one, "red mug.stl")
    file = add_version(admin, two, "red mug.stl", CUBE + b"two").json()
    printer = _add(admin, u1)
    assert admin.send("GET", f"/printers/{printer['id']}/fits").json() == []
    u1.start("red mug_PLA_3h1m.gcode")
    _look()
    assert _live(admin)["unknown"]
    fits = admin.send("GET", f"/printers/{printer['id']}/fits").json()
    assert {fit["project_id"] for fit in fits} == {one["id"], two["id"]}
    assert _claim(admin, two, file, plate=2) == (204, "")
    job = _live(admin)
    assert (job["job"]["project"], job["job"]["plate"], job["job"]["sure"]) == ("Two", 2, True)
    assert (job["unknown"], job["file"]) == (False, None)
    # Nothing is left to choose.
    assert admin.send("GET", f"/printers/{printer['id']}/fits").json() == []
    assert _claim(admin, one, reload(admin, one)["files"][0]) == (409, "job_gone")
    start_again()
    _look()
    assert _live(admin)["job"]["project"] == "Two"
    # The name of the job is not kept, only the choice.
    assert "3h1m" not in _dump()
    _end(u1)
    (offer,) = _offers(admin)
    assert (offer["project"], offer["plate"], offer["sure"]) == ("Two", 2, True)
    # The next one is another story, even with the same name.
    u1.start("red mug_PLA_3h1m.gcode")
    _look()
    assert _live(admin)["unknown"]
    _end(u1)
    assert len(_offers(admin)) == 1


def test_only_in_a_project_that_one_may_change(
    admin: Browser, invite: Callable[..., Browser], u1: FakePrinter
) -> None:
    """The others are not even named."""
    lamp, secret = new_project(admin, "Lamp"), new_project(admin, "Secret")
    shade = add_version(admin, lamp, "red mug.stl").json()
    hidden = add_version(admin, secret, "red mug.stl", CUBE + b"2").json()
    printer = _add(admin, u1)
    u1.start("red mug_PLA_3h1m.gcode")
    _look()
    bob, path = invite("bob"), f"/printers/{printer['id']}/fits"
    assert bob.send("GET", path).json() == []
    member = {"username": "bob", "role": "viewer"}
    admin.send("PUT", f"/projects/{lamp['id']}/members", member)
    assert bob.send("GET", path).json() == []
    assert _claim(bob, lamp, shade) == (404, "not_found")
    admin.send("PUT", f"/projects/{lamp['id']}/members", {**member, "role": "editor"})
    assert [fit["project_id"] for fit in bob.send("GET", path).json()] == [lamp["id"]]
    assert _claim(bob, secret, hidden) == (404, "not_found")
    # A file of another project, a version that does not exist, a printer neither.
    assert _claim(bob, lamp, hidden) == (404, "not_found")
    wrong = {"file_id": shade["id"], "number": 9}
    assert _claim(bob, lamp, shade, version=wrong) == (404, "not_found")
    assert bob.send("GET", f"/printers/{lamp['id']}/fits").status_code == 404
    assert _claim(bob, lamp, shade) == (204, "")
    assert _live(bob)["job"]["project"] == "Lamp"


def test_a_choice_that_comes_too_late(admin: Browser, u1: FakePrinter) -> None:
    """The job ended a second ago: the next one is not taken for it."""
    project = new_project(admin, "Lamp")
    file = add_version(admin, project, "shade.stl").json()
    _add(admin, u1)
    assert _claim(admin, project, file) == (409, "job_gone")
    u1.start("something_PLA_1h.gcode")
    _look()
    u1.end(at=time.time())
    assert _claim(admin, project, file) == (409, "job_gone")
    u1.start("another_PLA_1h.gcode")
    _look()
    assert _live(admin)["unknown"]
    _end(u1)
    assert _offers(admin) == []


def test_a_choice_that_nothing_holds_any_more(admin: Browser, u1: FakePrinter) -> None:
    """The version is deleted, the printer forgets the job, or it is not the same printer."""
    project = new_project(admin, "Lamp")
    file = add_version(admin, project, "shade.stl").json()
    printer = _add(admin, u1)
    u1.start("something_PLA_1h.gcode")
    _look()
    assert _claim(admin, project, file) == (204, "")
    # Its history was cleared, and it works on something else.
    u1.jobs.clear()
    u1.start("another_PLA_1h.gcode")
    _look()
    assert _live(admin)["unknown"]
    assert _claim(admin, project, file) == (204, "")
    body = {"name": "U1", "settings": {"address": u1.address, "key": SECRET}}
    admin.send("PUT", f"/printers/{printer['id']}", body)
    assert _live(admin)["unknown"]
    assert _claim(admin, project, file) == (204, "")
    admin.send("DELETE", f"/projects/{project['id']}/files/{file['id']}")
    assert _live(admin)["job"]["object"] is None
    _end(u1)
    assert _offers(admin) == []


def _memory(browser: Browser, project: dict[str, Any]) -> dict[str, Any]:
    answer = browser.send("GET", f"/projects/{project['id']}/printer-jobs")
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_print_is_filled_in_from_the_printer(admin: Browser, u1: FakePrinter) -> None:
    """Whatever Slicebook knew of it, and without keeping what it reads."""
    project = new_project(admin, "Lamp")
    file = add_version(admin, project, "shade.stl").json()
    # Before the printer was even added.
    u1.start("folder/gift for my sister_PLA_1h.gcode")
    u1.end("cancelled", used=200, at=time.time() - 40 * 86400)
    _add(admin, u1)
    u1.start("shade_PLA_1h.gcode")
    _end(u1)
    u1.start("now_PLA_1h.gcode")
    _look()
    (shade, gift), away = _memory(admin, project)["jobs"], _memory(admin, project)["away"]
    assert away == []
    # Also before the first look, once Slicebook starts again.
    start_again()
    assert _memory(admin, project) == {"jobs": [shade, gift], "away": []}
    assert (gift["file"], gift["result"], gift["grams"]) == (
        "gift for my sister_PLA_1h.gcode",
        "failed",
        3,
    )
    assert (gift["version"], gift["offer"]) == (None, None)
    assert (shade["printer"], shade["seconds"], shade["result"]) == ("U1", 1234, "success")
    assert shade["version"] == {"file_id": file["id"], "number": 1}
    assert shade["filament"][1] == {**PETG, "brand": None, "loaded": False}
    (offer,) = _offers(admin)
    assert shade["offer"] == offer["id"]
    assert "gift" not in _dump()
    # The field of the date has no seconds. What is written down is not proposed again.
    body = {
        "result": "success",
        "printer": "U1",
        "printed_at": f"{shade['printed_at'][:16]}:00Z",
        "offer": shade["offer"],
    }
    # In another project: the printer, or Slicebook, was wrong.
    other = new_project(admin, "Vase")
    assert admin.send("POST", f"/projects/{other['id']}/prints", body).status_code == 201
    assert _offers(admin) == []
    assert [job["file"] for job in _memory(admin, project)["jobs"]] == [gift["file"]]


BLACK = ("Acme", "PLA", "202020FF")
ORANGE = ("Acme", "PETG", "F08020FF")


def _used(filament: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    names = ("brand", "material", "color", "grams", "loaded")
    return [tuple(one[name] for name in names) for one in filament]


def test_an_offer_says_what_was_in_the_printer(admin: Browser, u1: FakePrinter) -> None:
    """Rather than the colours of the file, also when the spools are taken out before the end."""
    project = new_project(admin, "Lamp")
    add_version(admin, project, "shade.stl")
    _add(admin, u1)
    u1.start("shade_PLA_1h.gcode")
    u1.load(ORANGE, BLACK, order=[1, 0])
    _look()
    # Out of reach for a while, then the first one is already back in its box.
    u1.mood = 503
    _look()
    u1.mood = None
    u1.load(ORANGE, None, order=[1, 0])
    _look()
    _end(u1)
    (offer,) = _offers(admin)
    expected = [("Acme", "PLA", "#202020", 10, True), ("Acme", "PETG", "#f08020", 5, True)]
    assert _used(offer["filament"]) == expected
    # The printer itself only remembers the file.
    (job,) = _memory(admin, project)["jobs"]
    assert (job["offer"], _used(job["filament"])) == (offer["id"], expected)
    assert "Acme" in _dump()
    admin.send("DELETE", f"/offers/{offer['id']}")
    (job,) = _memory(admin, project)["jobs"]
    assert _used(job["filament"])[0] == (None, "PLA", "#111111", 10, False)
    assert "Acme" not in _dump()


def test_what_is_loaded_goes_with_its_job(admin: Browser, u1: FakePrinter) -> None:
    """Never with the next one, nor with one that Slicebook did not see."""
    project = new_project(admin, "Lamp")
    add_version(admin, project, "shade.stl")
    _add(admin, u1)
    # A single head says something: the other filament is the one of the file.
    u1.load(BLACK)
    u1.start("shade_PLA_1h.gcode")
    _look()
    _end(u1)
    # The same file again, quicker than a look.
    u1.start("shade_PLA_1h.gcode")
    _end(u1)
    # Something else, of which nothing is kept.
    u1.start("secret gift_PLA_1h.gcode")
    _look()
    _end(u1)
    assert next(iter(printers._watched.values())).loaded is None
    newest, first = _offers(admin)
    assert [one[4] for one in _used(newest["filament"])] == [False, False]
    assert _used(first["filament"])[0] == ("Acme", "PLA", "#202020", 10, True)
    assert first["filament"][1]["material"] == "PLA"


HIPS = "HIPS.STL_ID_2_COPY_0"


def test_an_object_that_was_stopped(admin: Browser, u1: FakePrinter) -> None:
    """The printer went to the end without it: the others are good."""
    project = new_project(admin, "Figure")
    plate = plate_of(("chest", 60), ("legs", 60), ("hips", 40), ("arms", 40))
    add_version(admin, project, "chest.gcode", plate)
    _read(admin, project)
    _add(admin, u1)
    u1.start("chest_PLA_8h.gcode", plate)
    _look()
    u1.stopped = [HIPS]
    _look()
    _end(u1)
    (offer,) = _offers(admin)
    assert (offer["result"], offer["stopped"]) == ("partial", [HIPS])
    assert (offer["plates"], offer["pieces"]) == (1, 4)

    # The same file again. Until it starts, the printer still says it of the one before.
    _look(3)
    u1.start("chest_PLA_8h.gcode", plate)
    _look()
    _end(u1)
    # Then one that is given up: nothing on it is good.
    u1.start("chest_PLA_8h.gcode", plate)
    u1.stopped = [HIPS]
    _look()
    _end(u1, "cancelled")
    assert [(one["result"], one["stopped"]) for one in _offers(admin)] == [
        ("failed", [HIPS]),
        ("success", []),
        ("partial", [HIPS]),
    ]


def test_objects_that_were_stopped_while_slicebook_was_away(
    admin: Browser, u1: FakePrinter
) -> None:
    """The printer only knows it of its last job, and of a file that is not sliced nobody counts."""
    project = new_project(admin, "Figure")
    add_version(admin, project, "chest.stl")
    _add(admin, u1)
    start_again()
    for _ in range(2):
        u1.start("chest_PLA_8h.gcode")
        u1.end(at=time.time())
    u1.stopped = [HIPS]
    _look()
    found = [(one["result"], one["stopped"], one["pieces"]) for one in _offers(admin)]
    assert found == [("partial", ["unknown-1"], None), ("success", [], None)]


def test_a_file_of_several_plates_without_the_one_that_was_printed(
    admin: Browser, u1: FakePrinter
) -> None:
    """Someone has to say which: nobody knows how many objects were on it either."""
    project = new_project(admin, "Lamp")
    add_version(admin, project, "lamp.stl")
    _add(admin, u1)
    u1.start("lamp_PLA_1h.gcode")
    _look()
    _end(u1)
    plates = [{"number": number, "picture": None, "pieces": [{}, {}]} for number in (1, 2)]
    with open_database() as db:
        db.scalars(select(FileVersion)).one().details = {"plates": plates}
        db.commit()
    (offer,) = _offers(admin)
    assert (offer["plate"], offer["plates"], offer["pieces"]) == (None, 2, None)
    with open_database() as db:
        db.scalars(select(Offer)).one().plate = 2
        db.commit()
    (offer,) = _offers(admin)
    assert (offer["plate"], offer["plates"], offer["pieces"]) == (2, 2, 2)


def test_who_may_read_what_a_printer_remembers(
    admin: Browser,
    invite: Callable[..., Browser],
    browser: Callable[..., Browser],
    u1: FakePrinter,
) -> None:
    """Those who may write in the project. Names are for administrators, and not for a token."""
    project = new_project(admin, "Lamp")
    path = f"/projects/{project['id']}/printer-jobs"
    _add(admin, u1)
    u1.start("gift for my sister_PLA_1h.gcode")
    _end(u1)
    bob = invite("bob")
    assert bob.send("GET", path).status_code == 404
    member = {"username": "bob", "role": "viewer"}
    admin.send("PUT", f"/projects/{project['id']}/members", member)
    assert bob.send("GET", path).status_code == 403
    admin.send("PUT", f"/projects/{project['id']}/members", {**member, "role": "editor"})
    (job,) = _memory(bob, project)["jobs"]
    assert (job["file"], job["seconds"], job["grams"]) == (None, 1234, 15)
    created = admin.send("POST", "/me/tokens", {"name": "script"}).json()
    script = browser(headers={"Authorization": f"Bearer {created['secret']}"})
    assert _memory(script, project)["jobs"][0]["file"] is None
    settings = admin.send("GET", "/settings").json()["settings"]
    admin.send("PUT", "/settings", {**settings, "print_journal": False})
    assert admin.send("GET", path).json()["code"] == "journal_off"


def test_a_printer_whose_memory_makes_no_sense(
    admin: Browser, u1: FakePrinter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is named like one that is away, and the jobs of the others are there."""
    project = new_project(admin, "Lamp")
    _add(admin, u1)
    u1.start("shade_PLA_1h.gcode")
    _end(u1)
    real = printers._finished

    def finished(printer: Printer) -> list[Finished]:
        if printer.name == "Strange":
            raise ValueError("what nobody thought of")
        return real(printer)

    with fake_printer() as strange:
        body = {"kind": "moonraker", "name": "Strange", "settings": {"address": strange.address}}
        admin.send("POST", "/printers", body)
        monkeypatch.setattr(printers, "_finished", finished)
        found = _memory(admin, project)
    assert (len(found["jobs"]), found["away"]) == (1, ["Strange"])


def test_a_printer_that_does_not_answer_is_named(admin: Browser, u1: FakePrinter) -> None:
    """The others are still read, and nobody waits for one that is known to be off."""
    project = new_project(admin, "Lamp")
    _add(admin, u1)
    u1.start("shade_PLA_1h.gcode")
    _end(u1)
    with fake_printer() as off:
        body = {"kind": "moonraker", "name": "Off", "settings": {"address": off.address}}
        admin.send("POST", "/printers", body)
        # Known to be there: asked, and it does not answer.
        off.mood = 503
        asked = len(off.asked)
        found = _memory(admin, project)
        assert (len(found["jobs"]), found["away"], len(off.asked)) == (1, ["Off"], asked + 1)
        _look()
        asked = len(off.asked)
        assert (_memory(admin, project)["away"], len(off.asked)) == (["Off"], asked)
