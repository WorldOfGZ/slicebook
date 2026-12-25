"""Integrations: switched on without a restart, and never in the way."""

import io
import time
import zipfile
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from conftest import Browser
from integrations.spoolman import GALAXY, ORANGE, FakeSpoolman, fake_spoolman
from library import add_version, folder, manifest, new_project, reload
from metadata.test_readers import _bambu
from pydantic import BaseModel
from sqlalchemy import select, update

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.integrations import catalogue
from slicebook.integrations.contract import Capability, FilamentSource, Manifest, Spool
from slicebook.integrations.spoolman.integration import Spoolman
from slicebook.models import IntegrationConfig, Print
from slicebook.services import spools, upkeep

SECRET = "s3cret-word"


@pytest.fixture
def spoolman() -> Iterator[FakeSpoolman]:
    """A pretend server."""
    with fake_spoolman() as fake:
        yield fake


def _switch(admin: Browser, name: str, enabled: bool = True, **settings: object) -> dict[str, Any]:
    body = {"enabled": enabled, "settings": settings}
    answer = admin.send("PUT", f"/integrations/{name}", body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _write(admin: Browser, project: dict[str, Any], **fields: object) -> dict[str, Any]:
    path = f"/projects/{project['id']}/prints"
    answer = admin.send("POST", path, {"result": "success", **fields})
    assert answer.status_code == 201, answer.text
    return answer.json()


def _print(admin: Browser, project: dict[str, Any]) -> dict[str, Any]:
    return reload(admin, project)["prints"][0]


def _features(browser: Browser) -> list[str]:
    return browser.send("GET", "/session").json()["features"]


def test_nothing_is_on_by_default(admin: Browser, spoolman: FakeSpoolman) -> None:
    """The catalogue says what exists, and what talks to something else."""
    found = {one["id"]: one for one in admin.send("GET", "/integrations").json()}
    assert {name: one["outgoing"] for name, one in found.items()} == {
        "cost": False,
        "spoolman": True,
    }
    assert not any(one["enabled"] or one["state"] for one in found.values())
    assert _features(admin) == []
    assert admin.send("GET", "/spools").status_code == 503
    texts = found["spoolman"]["texts"]
    assert set(texts) >= {"en", "fr"}
    for field in found["spoolman"]["fields"]:
        assert field["name"] in texts["en"], field
    assert [(one["name"], one["kind"]) for one in found["spoolman"]["fields"]] == [
        ("address", "url"),
        ("username", "text"),
        ("password", "secret"),
        ("page_address", "text"),
    ]
    project = new_project(admin)
    assert _write(admin, project, grams=10)["cost"] is None
    assert spoolman.asked == []


def test_spoolman_is_switched_on_without_a_restart(admin: Browser, spoolman: FakeSpoolman) -> None:
    """It works at once, stops at once, and keeps its settings."""
    on = _switch(admin, "spoolman", address=spoolman.address)
    assert (on["enabled"], on["state"]["problem"]) == (True, None)
    assert _features(admin) == ["filament_source"]
    spools = admin.send("GET", "/spools").json()
    assert [(one["number"], one["name"], one["left"]) for one in spools] == [
        ("1", "Prusament Orange", 120),
        ("2", "Galaxy", None),
    ]
    page = f"{spoolman.address}/spool/show/1"
    assert (spools[0]["page"], spools[0]["source"]) == (page, "Spoolman")
    off = _switch(admin, "spoolman", enabled=False)
    assert (off["enabled"], off["state"]) == (False, None)
    assert off["fields"][0]["value"] == spoolman.address
    assert _features(admin) == []
    detail = [entry["detail"] for entry in admin.send("GET", "/activity").json()[:2]]
    assert detail == ["spoolman: off", "spoolman: on"]


def test_one_that_does_not_answer_says_so(admin: Browser, spoolman: FakeSpoolman) -> None:
    """It stays on: the server may only be asleep."""
    spoolman.mood = 401
    on = _switch(admin, "spoolman", address=spoolman.address)
    assert (on["enabled"], on["state"]["problem"]) == (True, "refused")
    assert admin.send("GET", "/spools").json()["code"] == "integration_failed"
    spoolman.mood = None
    tried = admin.send("POST", "/integrations/spoolman/check").json()
    assert tried["state"]["problem"] is None


def test_wrong_settings_are_refused(admin: Browser) -> None:
    """And nothing is switched on."""
    for name, settings in (
        ("spoolman", {}),
        ("spoolman", {"address": "nas:7912"}),
        ("spoolman", {"address": "file:///etc/passwd"}),
        ("cost", {"power": -5}),
        ("cost", {"unknown": 1}),
    ):
        body = {"enabled": True, "settings": settings}
        answer = admin.send("PUT", f"/integrations/{name}", body)
        assert (answer.status_code, answer.json()["code"]) == (422, "wrong_settings"), settings
    assert admin.send("PUT", "/integrations/other", {"enabled": True}).status_code == 404
    assert _features(admin) == []


def test_only_administrators_choose(admin: Browser, invite: Callable[..., Browser]) -> None:
    """Members use the spools, viewers do not even see them."""
    bob = invite("bob")
    for method, path in (
        ("GET", "/integrations"),
        ("PUT", "/integrations/cost"),
        ("POST", "/integrations/cost/check"),
    ):
        assert bob.send(method, path, {"enabled": True}).status_code == 403
    _switch(admin, "cost")
    assert _features(bob) == ["cost_provider"]
    assert invite("eve", role="viewer").send("GET", "/spools").status_code == 403


def test_a_password_is_never_shown_again(admin: Browser, spoolman: FakeSpoolman) -> None:
    """Encrypted in the database, kept when it is not typed, and never sent to another address."""
    on = _switch(admin, "spoolman", address=spoolman.address, username="me", password=SECRET)
    assert SECRET not in str(on)
    assert on["fields"][2] == {
        "name": "password",
        "kind": "secret",
        "required": False,
        "value": None,
        "known": True,
        "group": None,
        "suggestion": None,
        "nullable": False,
    }
    with open_database() as db:
        assert SECRET not in str(db.scalars(select(IntegrationConfig)).one().settings)
    spoolman.logins.clear()
    _switch(admin, "spoolman", username="you")
    assert spoolman.logins[-1] == "Basic eW91OnMzY3JldC13b3Jk"
    assert _switch(admin, "spoolman", password="")["fields"][2]["known"] is False
    _switch(admin, "spoolman", password=SECRET)
    moved = _switch(admin, "spoolman", address=f"{spoolman.address}/other")
    assert moved["fields"][2]["known"] is False


def test_a_print_says_which_spools_it_used(admin: Browser, spoolman: FakeSpoolman) -> None:
    """Here only: what is left on them is not ours to say (docs/adr/0028)."""
    _switch(admin, "spoolman", address=spoolman.address)
    project = new_project(admin)
    chosen = [{"id": ORANGE, "grams": 41.2}, {"id": GALAXY, "grams": 5}]
    entry = _write(admin, project, spools=chosen)
    assert entry["grams"] == 46.2
    assert [(one["name"], one["grams"]) for one in entry["spools"]] == [
        ("Prusament Orange", 41.2),
        ("Galaxy", 5),
    ]
    path = f"/projects/{project['id']}/prints/{entry['id']}"
    body = {"result": "partial", "spools": [{"id": ORANGE, "grams": 40}]}
    changed = admin.send("PUT", path, body).json()
    assert [(one["name"], one["grams"]) for one in changed["spools"]] == [("Prusament Orange", 40)]
    # Not a word about the spools: they stay.
    kept = admin.send("PUT", path, {"result": "failed"}).json()
    assert len(kept["spools"]) == 1
    # What a spool was used for.
    _write(admin, new_project(admin, "Vase"))
    for spool, titles in ((ORANGE, [project["title"]]), (GALAXY, [])):
        found = admin.send("GET", f"/prints?spool={spool}").json()
        assert [one["project"] for one in found] == titles
    admin.send("DELETE", path)
    with open_database() as db:
        upkeep.run(db)
    assert spoolman.written == []


def test_a_print_is_written_down_while_spoolman_is_away(
    admin: Browser, spoolman: FakeSpoolman
) -> None:
    """The number of the spool is all that is known of it."""
    _switch(admin, "spoolman", address=spoolman.address)
    spoolman.mood = 401
    entry = _write(admin, new_project(admin), spools=[{"id": ORANGE, "grams": 12}])
    assert [(one["name"], one["grams"]) for one in entry["spools"]] == [("#1", 12)]


def test_a_number_that_is_given_again_is_another_spool(
    admin: Browser, spoolman: FakeSpoolman
) -> None:
    """Spoolman gives the number of the last spool to the next one, once it is deleted."""
    _switch(admin, "spoolman", address=spoolman.address)
    project = new_project(admin)
    entry = _write(admin, project, spools=[{"id": GALAXY, "grams": 5}])
    blue = {"id": 9, "name": "Blue", "material": "PLA", "color_hex": "0000ff"}
    spoolman.spools[2] = {"id": 2, "registered": "2026-12-24T08:00:00Z", "filament": blue}
    after = admin.send("GET", "/spools").json()[1]
    assert (after["number"], after["name"]) == ("2", "Blue")
    assert after["id"] != GALAXY
    # The new one was used for nothing, and the print keeps what it knows of the old one.
    assert admin.send("GET", f"/prints?spool={after['id']}").json() == []
    path = f"/projects/{project['id']}/prints/{entry['id']}"
    for spool, name in ((GALAXY, "Galaxy"), (after["id"], "Blue")):
        body = {"result": "success", "spools": [{"id": spool, "grams": 6}]}
        changed = admin.send("PUT", path, body).json()["spools"]
        assert [(one["id"], one["name"]) for one in changed] == [(spool, name)]
    assert len(admin.send("GET", f"/prints?spool={after['id']}").json()) == 1
    # A program may only know the number: it is the one of today.
    named = _write(admin, project, spools=[{"id": "2", "grams": 1}])["spools"]
    assert [(one["id"], one["name"]) for one in named] == [(after["id"], "Blue")]


def _used(*ids: str) -> list[str]:
    """The spools of the only print, once it has these. No identifier: as they are."""
    with open_database() as db:
        (entry,) = db.scalars(select(Print))
        if ids:
            entry.spools = [
                {**used, "id": spool} for used, spool in zip(entry.spools, ids, strict=True)
            ]
            db.commit()
        return [used["id"] for used in entry.spools]


def _settle() -> bool:
    with open_database() as db:
        return spools.settle(db)


def test_older_prints_find_their_spools_again(admin: Browser, spoolman: FakeSpoolman) -> None:
    """They only have a number, that another spool may have got since."""
    _switch(admin, "spoolman", address=spoolman.address)
    chosen = [{"id": ORANGE, "grams": 41.2}, {"id": GALAXY, "grams": 5}]
    _write(admin, new_project(admin), spools=chosen)
    spoolman.spools[2]["registered"] = "2099-01-01T00:00:00Z"
    _used("1", "2")
    spoolman.mood = 500
    assert not _settle()
    assert _used() == ["1", "2"]
    spoolman.mood = None
    for _day in range(2):
        assert _settle()
        assert _used() == [ORANGE, "2"]
    # Without an integration that knows them, they stay as they are.
    _used("1", "2")
    _switch(admin, "spoolman", enabled=False)
    assert not _settle()
    assert _used() == ["1", "2"]


def test_an_older_print_keeps_its_date(admin: Browser, spoolman: FakeSpoolman) -> None:
    """Its other spool, whose number was given again since, would be taken for the new one."""
    _switch(admin, "spoolman", address=spoolman.address)
    chosen = [{"id": ORANGE, "grams": 41.2}, {"id": GALAXY, "grams": 5}]
    _write(admin, new_project(admin), spools=chosen)
    _used("1", "2")
    written = datetime(2026, 12, 10, tzinfo=UTC)
    with open_database() as db:
        db.execute(update(Print).values(updated_at=written))
        db.commit()
    spoolman.spools[2]["registered"] = "2026-12-20T00:00:00Z"
    for _day in range(2):
        assert _settle()
        assert _used() == [ORANGE, "2"]
    with open_database() as db:
        assert db.scalars(select(Print.updated_at)).all() == [written]


# What the pretend server says of the second one.
TWO_COLORS = {"colors": ["#111111", "#ff0000"], "side_by_side": False, "finishes": []}


def test_a_print_keeps_what_its_spools_look_like(admin: Browser, spoolman: FakeSpoolman) -> None:
    """Every colour, and not only the first one. An export has them too."""
    _switch(admin, "spoolman", address=spoolman.address)
    _switch(admin, "cost")
    assert [one["look"] for one in admin.send("GET", "/spools").json()] == [None, TWO_COLORS]
    project = new_project(admin)
    chosen = [{"id": ORANGE, "grams": 41.2}, {"id": GALAXY, "grams": 5}]
    entry = _write(admin, project, spools=chosen)
    assert [one["look"] for one in entry["spools"]] == [None, TWO_COLORS]
    assert [one["look"] for one in entry["cost"]["filaments"]] == [None, TWO_COLORS]
    between = ["2020-01-01T00:00:00Z", "2100-01-01T00:00:00Z"]
    use = admin.send("GET", "/prints/filament?" + "&".join(f"between={one}" for one in between))
    assert [one["look"] for one in use.json()["filaments"]] == [None, TWO_COLORS]

    (kept,) = manifest(project)["prints"]
    assert "look" not in kept["spools"][0]
    assert kept["spools"][1]["look"] == TWO_COLORS
    content = admin.send_raw(f"/projects/{project['id']}/export").content
    with zipfile.ZipFile(io.BytesIO(content)) as exported:
        exported.extractall(get_settings().library_dir / "_import")
    started = admin.send("POST", "/imports", {"name": "desk-lamp", "title": "Copy"})
    assert started.status_code == 202, started.text
    job: dict[str, Any] = {}
    for _ in range(400):
        job = admin.send("GET", "/imports").json()[0]["job"]
        if job["state"] == "done":
            break
        time.sleep(0.05)
    (copy,) = reload(admin, {"id": job["project_id"]})["prints"]
    assert [one["look"] for one in copy["spools"]] == [None, TWO_COLORS]
    assert [one["look"] for one in copy["cost"]["filaments"]] == [None, TWO_COLORS]


def test_older_prints_get_the_look_of_their_spools(admin: Browser, spoolman: FakeSpoolman) -> None:
    """They were written down with one colour. One that is gone since keeps it alone."""
    _switch(admin, "spoolman", address=spoolman.address)
    project = new_project(admin)
    chosen = [{"id": ORANGE, "grams": 41.2}, {"id": GALAXY, "grams": 5}]
    _write(admin, project, spools=chosen)

    def looks() -> list[object]:
        (entry,) = reload(admin, project)["prints"]
        return [one["look"] for one in entry["spools"]]

    with open_database() as db:
        (entry,) = db.scalars(select(Print))
        entry.spools = [
            {name: value for name, value in used.items() if name != "look"} for used in entry.spools
        ]
        db.commit()
    assert looks() == [None, None]
    gone = spoolman.spools.pop(2)
    assert _settle()
    assert looks() == [None, None]
    spoolman.spools[2] = gone
    assert _settle()
    assert looks() == [None, TWO_COLORS]
    # Each one has its answer now: there is nothing left to ask.
    spoolman.asked.clear()
    assert _settle()
    assert spoolman.asked == []


class _Nothing(BaseModel):
    """No settings."""


class _Shelf(FilamentSource):
    """Another manager of spools, that gives the same numbers to its own."""

    settings_type = _Nothing

    def __init__(self, _settings: _Nothing) -> None:
        """Nothing to remember."""

    def spools(self) -> list[Spool]:
        return [Spool("1", "Blue of the shelf", "PLA", "#0000ff", 500, 20, None)]


def _use_instead(monkeypatch: pytest.MonkeyPatch, enabled: bool = True) -> None:
    """Switch the shelf on, and Spoolman off."""
    load, known = catalogue.load, catalogue.manifests()
    shelf = Manifest(
        id="shelf", name="Shelf", capabilities=[Capability.FILAMENT_SOURCE], outgoing=False
    )
    monkeypatch.setattr(catalogue, "manifests", lambda: {**known, "shelf": shelf})
    monkeypatch.setattr(catalogue, "load", lambda name: _Shelf if name == "shelf" else load(name))
    with open_database() as db:
        for row in db.scalars(select(IntegrationConfig)):
            row.enabled = False
        db.add(IntegrationConfig(integration="shelf", settings={}, enabled=enabled))
        db.commit()


def test_another_manager_never_gets_the_spools_of_spoolman(
    admin: Browser, spoolman: FakeSpoolman, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same number is another spool there: what was written before stays as it is."""
    _switch(admin, "spoolman", address=spoolman.address)
    project = new_project(admin)
    old = _write(admin, project, spools=[{"id": ORANGE, "grams": 12}])
    assert (old["spools"][0]["id"], old["spools"][0]["source"]) == (ORANGE, "Spoolman")
    _use_instead(monkeypatch)
    # It cannot be chosen again, and what is added comes from the shelf.
    assert _print(admin, project)["spools"][0]["id"] == ""
    path = f"/projects/{project['id']}/prints/{old['id']}"
    body = {"result": "success", "grams": 15, "spools": [{"id": "1", "grams": 3}]}
    changed = admin.send("PUT", path, body).json()["spools"]
    assert [(one["id"], one["source"], one["name"], one["grams"]) for one in changed] == [
        ("", "Spoolman", "Prusament Orange", 12),
        ("1", "Shelf", "Blue of the shelf", 3),
    ]


def test_everything_works_without_any_integration(admin: Browser) -> None:
    """No spools, no costs, no printer: prints only hold what people write."""
    assert _features(admin) == []
    project = new_project(admin)
    # A window that was open before the integration was switched off still sends its spools.
    entry = _write(admin, project, printer="My printer", spools=[{"id": "1", "grams": 12}])
    assert (entry["printer"], entry["grams"], entry["spools"], entry["cost"]) == (
        "My printer",
        12,
        [],
        None,
    )
    assert admin.send("GET", "/printers").json() == []
    assert admin.send("GET", "/offers").json() == []
    assert admin.send("GET", "/spools").status_code == 503


def test_a_mistake_of_ours_stays_inside(
    admin: Browser, spoolman: FakeSpoolman, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The print is written down whatever happens in an integration."""
    _switch(admin, "spoolman", address=spoolman.address)

    def fail(*_args: object) -> None:
        raise KeyError("oops")

    monkeypatch.setattr(Spoolman, "spools", fail)
    entry = _write(admin, new_project(admin), spools=[{"id": "1", "grams": 12}])
    assert entry["spools"][0]["name"] == "#1"
    found = {one["id"]: one for one in admin.send("GET", "/integrations").json()}
    assert found["spoolman"]["state"]["problem"] == "internal"


def test_costs_of_files_and_prints(admin: Browser, spoolman: FakeSpoolman) -> None:
    """An estimate with the usual price, then the one of the spool. A print never moves after."""
    project = new_project(admin)
    add_version(admin, project, "plate.gcode.3mf", _bambu())
    for _ in range(400):
        if reload(admin, project)["files"][0]["versions"][0]["analysis"] == "done":
            break
        time.sleep(0.05)
    _switch(admin, "cost", filament_price=20, power=100, electricity_price=0.25)

    def estimate() -> dict[str, Any] | None:
        return reload(admin, project)["files"][0]["versions"][0]["cost"]

    # 41.2 g, and 2 h 36 min.
    assert estimate() == {
        "total": 0.89,
        "currency": "EUR",
        "parts": {"filament": 0.82, "electricity": 0.07},
        "basis": {
            "seconds": 9360,
            "grams": 41.2,
            "filament_price": 20,
            "power": 100,
            "electricity_price": 0.25,
        },
        "sale": None,
        "filaments": [
            {
                "name": None,
                "material": "PETG",
                "color": "#f0b010",
                "look": None,
                "grams": 41.2,
                "price_per_kg": 20,
                "price": 0.82,
                "price_of": "usual",
                "zero_price": False,
            }
        ],
        "printer": None,
    }
    add_version(admin, project, "arm.stl")
    # The home page shows it, and the settings find an example.
    recent = admin.send("GET", "/recent-files").json()
    costs = [(one["name"], one["cost"] and one["cost"]["total"]) for one in recent]
    assert costs == [("arm.stl", None), ("plate.gcode.3mf", 0.89)]
    sliced = admin.send("GET", "/recent-files?role=sliced").json()
    assert [one["name"] for one in sliced] == ["plate.gcode.3mf"]
    # A spool of that material and colour, at 29.90.
    _switch(admin, "spoolman", address=spoolman.address)
    found = estimate()
    assert found is not None
    assert (found["total"], found["basis"]["filament_price"]) == (1.3, 29.9)
    assert (found["filaments"][0]["name"], found["filaments"][0]["price"]) == (
        "Prusament Orange",
        1.23,
    )
    entry = _write(admin, project, seconds=7200, grams=120, spools=[{"id": ORANGE, "grams": 100}])
    # 100 g at 29.90, 20 g at 20, and 0.05 of electricity.
    assert entry["cost"]["total"] == 3.44
    assert manifest(project)["prints"][0]["cost"]["total"] == 3.44
    assert manifest(project)["prints"][0]["spools"][0] == {
        "name": "Prusament Orange",
        "material": "PETG",
        "color": "#f0b010",
        "grams": 100,
    }
    # Whoever sells sees a price as well, and the cost stays what it is.
    _switch(admin, "cost", margin=50, tax=20, failures=20)
    now = estimate()
    assert now is not None
    assert (now["parts"]["failures"], now["total"]) == (0.32, 1.62)
    assert now["sale"] == {"price": 3.89, "before_tax": 3.24, "margin": 1.62, "tax": 0.65}
    sold = _write(admin, project, seconds=7200, grams=100)["cost"]
    assert (sold["total"], sold["sale"]["price"], "failures" in sold["parts"]) == (
        2.05,
        4.92,
        False,
    )
    _switch(admin, "cost", filament_price=90)
    assert {one["cost"]["total"] for one in reload(admin, project)["prints"]} == {3.44, 2.05}
    _switch(admin, "cost", enabled=False)
    assert (_print(admin, project)["cost"], estimate()) == (None, None)
    assert (folder(project) / "_slicebook.json").exists()


def test_prices_are_tried_before_they_are_saved(
    admin: Browser, invite: Callable[..., Browser]
) -> None:
    """On the last file that says its time and its weight. Nothing is kept, not even a state."""
    path = "/integrations/cost/example"

    def example(**settings: object) -> Any:
        answer = admin.send("POST", path, {"settings": settings})
        assert answer.status_code == 200, answer.text
        return answer.json()

    assert example() is None
    project = new_project(admin)
    add_version(admin, project, "plate.gcode.3mf", _bambu())
    for _ in range(400):
        if reload(admin, project)["files"][0]["versions"][0]["analysis"] == "done":
            break
        time.sleep(0.05)
    found = example(filament_price=100, margin=50)
    assert (found["name"], found["cost"]["total"], found["cost"]["sale"]["price"]) == (
        "plate.gcode.3mf",
        4.12,
        8.24,
    )
    # What was saved counts where nothing is typed.
    _switch(admin, "cost", enabled=False, filament_price=50)
    assert example()["cost"]["total"] == 2.06
    (cost,) = (one for one in admin.send("GET", "/integrations").json() if one["id"] == "cost")
    assert (cost["enabled"], cost["state"]) == (False, None)
    assert admin.send("POST", path, {"settings": {"margin": 100}}).status_code == 422
    for other in ("spoolman", "moonraker", "nothing"):
        assert admin.send("POST", f"/integrations/{other}/example", {}).status_code == 404
    assert invite("bob").send("POST", path, {}).status_code == 403


def test_the_journal_says_how_often_prints_fail(admin: Browser) -> None:
    """Proposed once there are enough of them, and never saved alone."""

    def proposed() -> dict[str, Any]:
        (cost,) = (one for one in admin.send("GET", "/integrations").json() if one["id"] == "cost")
        asked = {one["name"]: one["suggestion"] for one in cost["fields"] if one["suggestion"]}
        assert asked == {"failures": "failed_prints"}
        assert next(one["value"] for one in cost["fields"] if one["name"] == "failures") == 0
        return cost["suggestions"]

    project = new_project(admin)
    for result in ("failed", "partial", *["success"] * 7):
        _write(admin, project, result=result)
    assert proposed() == {}
    _write(admin, project)
    assert proposed() == {"failed_prints": {"value": 10, "count": 10}}
    settings = admin.send("GET", "/settings").json()
    admin.send("PUT", "/settings", {**settings, "print_journal": False})
    assert proposed() == {}


def test_an_unknown_integration(admin: Browser) -> None:
    """Removed by an update, or never there."""
    assert admin.send("POST", "/integrations/nothing/check").status_code == 404
    body = {"enabled": True, "settings": {}}
    assert admin.send("PUT", "/integrations/nothing", body).status_code == 404
