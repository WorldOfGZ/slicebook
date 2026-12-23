"""The prices of each printer, linked or not (docs/adr/0026)."""

import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from conftest import Browser
from integrations.moonraker import FakePrinter, fake_printer
from library import add_version, manifest, new_project, reload
from metadata.test_readers import _bambu
from pydantic import BaseModel

from slicebook.core.database import open_database
from slicebook.integrations import catalogue
from slicebook.integrations.cost.integration import Costs
from slicebook.services import printers

# As the sliced file of the tests says. It takes 2 h 36 min, and 41.2 g.
SLICED = "Bambu Lab A1 mini"
# 1000 over 5000 hours is 0.20, and 120 W at 0.25 is 0.03.
OWN = {"price": 900, "upkeep": 100, "hours": 5000, "power": 120}


@pytest.fixture(autouse=True)
def forget_printers(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Nothing looks at them behind the back of a test."""
    monkeypatch.setattr(printers, "wake", lambda: None)
    printers._watched.clear()
    yield
    printers._watched.clear()


@pytest.fixture
def u1() -> Iterator[FakePrinter]:
    """A pretend printer."""
    with fake_printer() as fake:
        yield fake


def _costs(admin: Browser, enabled: bool = True) -> None:
    settings = {"filament_price": 20, "power": 100, "electricity_price": 0.25, "machine_price": 0.1}
    answer = admin.send("PUT", "/integrations/cost", {"enabled": enabled, "settings": settings})
    assert answer.status_code == 200, answer.text


def _sliced(admin: Browser) -> dict[str, Any]:
    project = new_project(admin)
    add_version(admin, project, "plate.gcode.3mf", _bambu())
    for _ in range(400):
        if reload(admin, project)["files"][0]["versions"][0]["analysis"] == "done":
            return project
        time.sleep(0.05)
    raise AssertionError("never read")


def _estimate(admin: Browser, project: dict[str, Any]) -> dict[str, Any]:
    return reload(admin, project)["files"][0]["versions"][0]["cost"]


def _setup(admin: Browser) -> dict[str, Any]:
    return admin.send("GET", "/printers/setup").json()


def _add(admin: Browser, name: str, **more: object) -> dict[str, Any]:
    answer = admin.send("POST", "/printers", {"name": name, **more})
    assert answer.status_code == 201, answer.text
    return answer.json()


def test_a_file_costs_what_its_printer_does(admin: Browser) -> None:
    """The printer that it names is proposed. Once it has prices, they count at once."""
    _costs(admin)
    project = _sliced(admin)
    usual = _estimate(admin, project)
    assert usual["parts"] == {"filament": 0.82, "electricity": 0.07, "machine": 0.26}
    assert (usual["printer"], usual["basis"]["machine_price"]) == (None, 0.1)
    setup = _setup(admin)
    assert setup["named"] == [{"name": SLICED, "files": 1}]
    assert [field["name"] for field in setup["costs"]["fields"]] == list(OWN)
    # Empty is not zero, and the form has to know it.
    assert {(field["value"], field["nullable"]) for field in setup["costs"]["fields"]} == {
        (None, True)
    }
    assert (setup["costs"]["own"], setup["costs"]["hour"]["total"]) == (False, 0.13)
    assert set(OWN) < set(setup["cost_texts"]["fr"])

    added = _add(admin, SLICED, costs=OWN)
    assert (added["kind"], added["fields"], added["problem"], added["files"]) == (None, [], None, 1)
    assert (added["costs"]["own"], added["costs"]["hour"]["parts"]) == (
        True,
        {"electricity": 0.03, "machine": 0.2},
    )
    now = _estimate(admin, project)
    assert now["parts"] == {"filament": 0.82, "electricity": 0.08, "machine": 0.52}
    assert now["printer"] == SLICED
    assert {name: now["basis"][name] for name in ("machine_cost", "machine_hours")} == {
        "machine_cost": 1000,
        "machine_hours": 5000,
    }
    assert _setup(admin)["named"] == []
    # The example of the settings of costs follows the same rule.
    example = admin.send("POST", "/integrations/cost/example", {"settings": {}}).json()
    assert (example["cost"]["printer"], example["cost"]["total"]) == (SLICED, now["total"])
    # What is emptied goes back to the usual prices, one field at a time.
    path = f"/printers/{added['id']}"
    admin.send("PUT", path, {"name": SLICED, "costs": {"power": None}})
    assert _estimate(admin, project)["parts"] == {
        "filament": 0.82,
        "electricity": 0.07,
        "machine": 0.52,
    }
    emptied = dict.fromkeys(OWN)
    assert (
        admin.send("PUT", path, {"name": SLICED, "costs": emptied}).json()["costs"]["own"] is False
    )
    assert _estimate(admin, project) == usual


def test_a_printer_that_is_not_linked_is_left_alone(admin: Browser) -> None:
    """It is there for its prices: nobody looks at it, and the home page does not show it."""
    _costs(admin)
    added = _add(admin, "Old one", costs=OWN)
    assert (added["looked"], added["kind"]) == (False, None)
    with open_database() as db:
        (printer,) = printers.configured(db)
        assert printers.linked(db) == []
        printers.look(db, printer)
        assert printers.live(printer) is None
        assert printers.form(printer) == []
    assert admin.send("GET", "/printers").json() == []
    assert "printer_source" not in admin.send("GET", "/session").json()["features"]
    refused = {"name": "Old one", "settings": {"address": "http://u1.lan"}}
    assert admin.send("PUT", f"/printers/{added['id']}", refused).status_code == 422


def test_one_that_gets_linked_keeps_its_prices(admin: Browser, u1: FakePrinter) -> None:
    """And the other way round: what links it stays when its prices change."""
    _costs(admin)
    added = _add(admin, "U1", costs=OWN)
    path = f"/printers/{added['id']}"
    link = {"kind": "moonraker", "settings": {"address": u1.address}}
    linked = admin.send("PUT", path, {"name": "U1", **link}).json()
    assert (linked["kind"], linked["problem"], linked["costs"]["own"]) == ("moonraker", None, True)
    assert [one["name"] for one in admin.send("GET", "/printers").json()] == ["U1"]
    changed = admin.send("PUT", path, {"name": "U1", "costs": {"hours": 10_000}}).json()
    assert changed["fields"][0]["value"] == u1.address
    assert changed["costs"]["hour"]["parts"]["machine"] == 0.1


def test_a_printer_answers_to_two_names(admin: Browser) -> None:
    """Slicers and people do not call it the same way."""
    _costs(admin)
    project = _sliced(admin)
    added = _add(admin, "The small one", slicer_name="  bambu lab a1  MINI ", costs=OWN)
    assert (added["slicer_name"], added["files"]) == ("bambu lab a1  MINI", 1)
    assert _setup(admin)["named"] == []
    assert _estimate(admin, project)["printer"] == "The small one"
    path = f"/projects/{project['id']}/prints"

    def written(printer: str) -> dict[str, Any]:
        body = {"result": "success", "seconds": 36_000, "printer": printer}
        return admin.send("POST", path, body).json()["cost"]

    # Ten hours.
    for name in ("the small one", SLICED):
        assert written(name)["parts"] == {"electricity": 0.3, "machine": 2}
    assert written("Another")["parts"] == {"electricity": 0.25, "machine": 1}
    assert written("")["printer"] is None
    assert "The small one" in {
        entry["cost"]["printer"] for entry in manifest(project)["prints"] if entry["cost"]
    }
    # Its own name again. A print keeps the cost that it had.
    named = admin.send("PUT", f"/printers/{added['id']}", {"name": "Mini", "slicer_name": ""})
    assert (named.json()["slicer_name"], named.json()["files"]) == (None, 0)
    assert _estimate(admin, project)["printer"] is None
    assert "The small one" in {
        entry["cost"]["printer"] for entry in reload(admin, project)["prints"]
    }


def test_an_hour_is_tried_before_it_is_saved(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """While someone types. Nothing is kept."""
    path = "/printers/hour"
    assert admin.send("POST", path, {"costs": {}}).status_code == 404
    _costs(admin)
    hour = admin.send("POST", path, {"costs": OWN}).json()
    assert (hour["total"], hour["parts"]) == (0.23, {"electricity": 0.03, "machine": 0.2})
    assert admin.send("POST", path, {"costs": {}}).json()["total"] == 0.13
    # A price says nothing without the hours that share it out.
    assert admin.send("POST", path, {"costs": {"price": 900}}).json()["total"] == 0.13
    for wrong in ({"price": -1}, {"hours": 10_000_000}):
        assert admin.send("POST", path, {"costs": wrong}).status_code == 422
        assert admin.send("POST", "/printers", {"name": "x", "costs": wrong}).status_code == 422
    assert _setup(admin)["printers"] == []
    assert invite("bob").send("POST", path, {"costs": {}}).status_code == 403


def test_prices_wait_while_costs_are_off(admin: Browser) -> None:
    """Printers are as before, and what was typed comes back with the costs."""
    _costs(admin)
    project = _sliced(admin)
    added = _add(admin, SLICED, costs=OWN)
    _costs(admin, enabled=False)
    setup = _setup(admin)
    assert (setup["named"], setup["costs"], setup["cost_texts"]) == ([], None, {})
    assert setup["printers"][0]["costs"] is None
    path = f"/printers/{added['id']}"
    assert admin.send("PUT", path, {"name": SLICED}).status_code == 200
    assert admin.send("PUT", path, {"name": SLICED, "costs": {"power": 1}}).status_code == 422
    _costs(admin)
    assert _setup(admin)["printers"][0]["costs"]["hour"]["total"] == 0.23
    assert _estimate(admin, project)["printer"] == SLICED


def test_prices_that_nobody_reads_do_not_count(admin: Browser) -> None:
    """Typed for another integration, whose names or limits were not the same."""
    _costs(admin)
    _add(admin, "U1", costs=OWN)
    for other in ({"power": "a lot"}, {"noise": 3}):
        with open_database() as db:
            (printer,) = printers.configured(db)
            printer.costs = other
            db.commit()
        (found,) = _setup(admin)["printers"]
        assert (found["costs"]["own"], found["costs"]["hour"]["total"]) == (False, 0.13)
        assert {field["value"] for field in found["costs"]["fields"]} == {None}


def test_another_integration_may_ask_nothing_of_printers(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One price for all is enough for it: printers are as if costs were off."""
    _costs(admin)
    project = _sliced(admin)
    _add(admin, SLICED, costs=OWN)
    monkeypatch.setattr(Costs, "printer_type", None)
    setup = _setup(admin)
    assert (setup["costs"], setup["named"]) == (None, [])
    assert _estimate(admin, project)["printer"] is None


def test_a_mistake_in_a_cost_does_not_hide_printers(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The page of the printers opens, without the price of an hour."""

    def fail(self: object, work: object) -> None:
        raise ZeroDivisionError

    _costs(admin)
    _add(admin, "U1", costs=OWN)
    monkeypatch.setattr(Costs, "cost", fail)
    (found,) = _setup(admin)["printers"]
    assert (found["costs"]["hour"], found["costs"]["own"]) == (None, True)
    assert isinstance(catalogue.texts("cost"), dict)


def test_every_price_of_a_printer_can_be_empty() -> None:
    """Whatever the integration: that is how a printer costs what the others do."""
    model = Costs.printer_type
    assert model is not None
    assert issubclass(model, BaseModel)
    assert set(model().model_dump().values()) == {None}
