"""The filament that prints used, added up."""

import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from conftest import Browser
from integrations.spoolman import GALAXY, ORANGE, FakeSpoolman, fake_spoolman
from library import add_version, new_project, plate_of, reload
from sqlalchemy import select

from slicebook.core.database import open_database
from slicebook.models import Print

# Midnight in Paris: what was printed before is of the month before.
OCTOBER, NOVEMBER, DECEMBER, JANUARY = (
    "2026-10-01T00:00:00+02:00",
    "2026-11-01T00:00:00+01:00",
    "2026-12-01T00:00:00+01:00",
    "2027-01-01T00:00:00+01:00",
)


@pytest.fixture
def spoolman() -> Iterator[FakeSpoolman]:
    """A pretend server."""
    with fake_spoolman() as fake:
        yield fake


def _switch(admin: Browser, name: str, enabled: bool = True, **settings: object) -> None:
    body = {"enabled": enabled, "settings": settings}
    assert admin.send("PUT", f"/integrations/{name}", body).status_code == 200


def _write(
    browser: Browser, project: dict[str, Any], day: str = "2026-12-10", **fields: object
) -> dict[str, Any]:
    body = {"result": "success", "printed_at": f"{day}T10:00:00Z", **fields}
    answer = browser.send("POST", f"/projects/{project['id']}/prints", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def _use(
    browser: Browser,
    *between: str,
    spool: str | None = None,
) -> dict[str, Any]:
    moments = between or (OCTOBER, NOVEMBER, DECEMBER, JANUARY)
    query = [f"between={one.replace('+', '%2B')}" for one in moments]
    if spool:
        query.append(f"spool={spool}")
    answer = browser.send("GET", f"/prints/filament?{'&'.join(query)}")
    assert answer.status_code == 200, answer.text
    return answer.json()


def _steps(use: dict[str, Any]) -> list[tuple[float, float]]:
    return [(one["grams"], one["lost"]) for one in use["steps"]]


def _filaments(use: dict[str, Any]) -> list[tuple[str | None, str | None, float, float]]:
    return [(one["name"], one["material"], one["grams"], one["lost"]) for one in use["filaments"]]


def _sliced(admin: Browser, project: dict[str, Any]) -> dict[str, Any]:
    """A file that announces 200 g of PETG."""
    add_version(admin, project, "lamp.gcode", plate_of(("arm", 100), ("foot", 100)))
    while (file := reload(admin, project)["files"][0])["versions"][0]["analysis"] != "done":
        time.sleep(0.05)
    return {"file_id": file["id"], "number": 1}


def test_nothing_was_printed(admin: Browser) -> None:
    """Every month is there, and there is nothing to say of what it cost."""
    use = _use(admin)
    assert (use["first"], use["prints"], use["silent"], use["paid"]) == (None, 0, 0, None)
    assert _steps(use) == [(0, 0)] * 3
    assert (use["filaments"], use["materials"]) == ([], [])


def test_each_month_has_its_prints_and_what_they_lost(admin: Browser) -> None:
    """All of a print that failed, or of a partial one that says nothing more."""
    project = new_project(admin)
    _write(admin, project, "2026-09-30", grams=1000)
    _write(admin, project, "2026-10-05", grams=100)
    _write(admin, project, "2026-10-06", grams=40, result="failed")
    # 23:30 in Greenwich is the next day in Paris.
    late = {"grams": 7, "printed_at": "2026-11-30T23:30:00Z"}
    _write(admin, project, **late)
    _write(admin, project, "2026-12-11", grams=50, result="partial", lost=12)
    _write(admin, project, "2026-12-12", grams=30, result="partial")
    _write(admin, project, "2026-12-13")
    use = _use(admin)
    assert _steps(use) == [(140, 40), (0, 0), (87, 42)]
    assert use["total"] == {"grams": 227, "lost": 82}
    assert (use["prints"], use["silent"]) == (5, 1)
    # Before the time that is asked about: it says since when there is something to see.
    assert use["first"] == "2026-09-30T10:00:00Z"
    # In any order, and once each.
    assert _steps(_use(admin, JANUARY, DECEMBER, DECEMBER)) == [(87, 42)]
    assert _steps(_use(admin, JANUARY, JANUARY)) == []


def test_moments_are_needed(admin: Browser) -> None:
    """With their offset: nobody guesses where the reader lives."""
    for query in ("", "?between=2026-12-01T00:00:00Z", "?between=2026-12-01&between=2027-01-01"):
        assert admin.send("GET", f"/prints/filament{query}").status_code == 422


def test_a_filament_is_the_sum_of_its_spools(admin: Browser, spoolman: FakeSpoolman) -> None:
    """The spools first, then what no spool gave, by material and colour."""
    _switch(admin, "spoolman", address=spoolman.address)
    project = new_project(admin)
    version = _sliced(admin, project)
    both = [{"id": ORANGE, "grams": 60}, {"id": GALAXY, "grams": 20}]
    _write(admin, project, spools=both, grams=80, result="partial", lost=20)
    _write(admin, project, spools=[{"id": ORANGE, "grams": 10}], grams=10)
    # The file knows its material, and nobody chose its spool.
    _write(admin, project, version=version, grams=30)
    # Half of it came from a spool.
    _write(admin, project, version=version, grams=30, spools=[{"id": GALAXY, "grams": 10}])
    _write(admin, project, grams=5)
    use = _use(admin)
    found = _filaments(use)
    assert found[0] == ("Prusament Orange", "PETG", 70, 15)
    assert ("Galaxy", "PLA", 30, 5) in found
    assert [one[2] for one in found if one[0] is None] == [50, 5]
    assert sum(one[2] for one in found) == use["total"]["grams"] == 155
    assert sum(one["grams"] for one in use["materials"]) == 155
    assert use["materials"][-1] == {"grams": 5, "lost": 0, "material": None}

    # A spool alone: what came from it, and since when.
    alone = _use(admin, spool=GALAXY)
    assert (alone["total"], alone["prints"], alone["silent"]) == ({"grams": 30, "lost": 5}, 2, 0)
    assert alone["paid"] is None
    assert _use(admin, spool="77")["first"] is None
    # The same number is another spool elsewhere.
    _switch(admin, "spoolman", enabled=False)
    assert _use(admin, spool=GALAXY)["prints"] == 0
    assert _use(admin)["total"]["grams"] == 155


def test_a_filament_has_its_colours(admin: Browser, spoolman: FakeSpoolman) -> None:
    """Older prints of the same spool, which only have one, do not hide them."""
    _switch(admin, "spoolman", address=spoolman.address)
    project = new_project(admin)
    for _time in range(2):
        _write(admin, project, spools=[{"id": GALAXY, "grams": 20}])
    with open_database() as db:
        older = db.scalars(select(Print).order_by(Print.id)).first()
        assert older
        older.spools = [{**used, "look": None} for used in older.spools]
        db.commit()
    (galaxy,) = _use(admin)["filaments"]
    assert (galaxy["grams"], galaxy["look"]["colors"]) == (40, ["#111111", "#ff0000"])


def test_without_a_spool_the_file_says_the_colour(admin: Browser) -> None:
    """Two slicers do not write the same white: those that look alike are one filament."""
    project = new_project(admin)

    def printed(color: str, grams: float, material: str = "PLA") -> None:
        name = f"{material}-{color[1:]}.gcode"
        content = (
            "; generated by OrcaSlicer 2.5.4 on 2026-12-01 at 10:00:00 UTC\n"
            f"; filament used [g] = {grams}\n"
            "; estimated printing time (normal mode) = 1h 0m 0s\n"
            f"; filament_colour = {color}\n; filament_type = {material}\n"
        )
        file = add_version(admin, project, name, content.encode()).json()
        while (
            next(one for one in reload(admin, project)["files"] if one["id"] == file["id"])[
                "versions"
            ][0]["analysis"]
            != "done"
        ):
            time.sleep(0.05)
        _write(admin, project, version={"file_id": file["id"], "number": 1}, grams=grams)

    printed("#FFFFFF", 30)
    printed("#F2F2F2", 50)
    printed("#F2F2F2", 5, "PETG")
    printed("#B3202C", 40)
    _write(admin, project, grams=7)
    found = [(one["material"], one["color"], one["grams"]) for one in _use(admin)["filaments"]]
    assert found == [
        ("PLA", "#f2f2f2", 80),
        ("PLA", "#b3202c", 40),
        (None, None, 7),
        ("PETG", "#f2f2f2", 5),
    ]


def test_the_filament_has_a_price(admin: Browser) -> None:
    """Of the filament alone, and only for the prints whose cost is known."""
    project = new_project(admin)
    _write(admin, project, grams=100)
    _switch(admin, "cost", filament_price=20, currency="USD")
    assert _use(admin)["paid"] is None
    _write(admin, project, grams=500)
    _switch(admin, "cost", filament_price=20, currency="EUR", power=1000, electricity_price=1)
    _write(admin, project, "2026-12-11", grams=100, seconds=3600)
    _write(admin, project, "2026-12-12", grams=200, result="partial", lost=50)
    use = _use(admin)
    assert use["paid"] == {"currency": "EUR", "grams": 300, "price": 6, "lost": 1}
    assert use["total"]["grams"] == 900
    # Kept, out of sight.
    _switch(admin, "cost", enabled=False)
    assert _use(admin)["paid"] is None


def test_a_print_keeps_its_filament_once_its_file_is_gone(admin: Browser) -> None:
    """In the words of its cost. Without one, only its weight stays."""
    project = new_project(admin)
    version = _sliced(admin, project)
    _write(admin, project, version=version, grams=30)
    _switch(admin, "cost", filament_price=20)
    _write(admin, project, version=version, grams=60)
    (whole,) = _use(admin)["materials"]
    assert whole["grams"] == 90
    assert whole["material"]
    admin.send("DELETE", f"/projects/{project['id']}/files/{version['file_id']}")
    found = {one["material"]: one["grams"] for one in _use(admin)["materials"]}
    assert found == {whole["material"]: 60, None: 30}


def test_a_cost_of_another_time_is_not_believed(admin: Browser, spoolman: FakeSpoolman) -> None:
    """The spools were corrected while costs were switched off."""
    _switch(admin, "spoolman", address=spoolman.address)
    _switch(admin, "cost", filament_price=20)
    project = new_project(admin)
    chosen = [{"id": ORANGE, "grams": 20}]
    entry = _write(admin, project, grams=50, spools=chosen, version=_sliced(admin, project))
    _switch(admin, "cost", enabled=False)
    path = f"/projects/{project['id']}/prints/{entry['id']}"
    body = {"result": "success", "printed_at": entry["printed_at"], "grams": 40, "spools": []}
    assert admin.send("PUT", path, body).status_code == 200
    with open_database() as db:
        (kept,) = db.query(Print)
        assert kept.cost is not None
        assert len(kept.cost["filaments"]) == 2
    assert [(name, grams) for name, _, grams, _ in _filaments(_use(admin))] == [(None, 40)]


def test_people_see_the_prints_of_their_projects(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """And nothing at all once the journal is switched off."""
    alice, bob = invite("alice"), invite("bob")
    _write(alice, new_project(alice), grams=10)
    _write(bob, new_project(bob), grams=5)
    grams = [_use(one)["total"]["grams"] for one in (alice, bob, admin)]
    assert grams == [10, 5, 15]
    settings = admin.send("GET", "/settings").json()["settings"]
    assert admin.send("PUT", "/settings", {**settings, "print_journal": False}).status_code == 200
    assert (_use(admin)["first"], _use(admin)["prints"]) == (None, 0)
