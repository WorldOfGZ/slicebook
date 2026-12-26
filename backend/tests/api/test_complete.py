"""What a complete object takes: how many of each file, its hardware, and what all of it costs."""

import io
import time
import uuid
import zipfile
from collections.abc import Callable
from typing import Any

import pytest
from conftest import Browser
from library import CUBE, add_version, allow_sharing, manifest, new_project, reload
from metadata.test_readers import _bambu

from slicebook.core.config import get_settings
from slicebook.integrations.contract import IntegrationError, Problem
from slicebook.integrations.cost.integration import Costs


def _costs(admin: Browser, **settings: object) -> None:
    body = {"enabled": True, "settings": {"filament_price": 20, **settings}}
    assert admin.send("PUT", "/integrations/cost", body).status_code == 200


def _add(browser: Browser, project: dict[str, Any], **fields: object) -> dict[str, Any]:
    body = {"name": "M3 screw", "quantity": 8, **fields}
    answer = browser.send("POST", f"/projects/{project['id']}/hardware", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def _count(admin: Browser, project: dict[str, Any], file: dict[str, Any], quantity: int) -> None:
    path = f"/projects/{project['id']}/files/{file['id']}"
    answer = admin.send("PATCH", path, {"quantity": quantity})
    assert (answer.status_code, answer.json()["quantity"]) == (200, quantity)


def _sliced(admin: Browser, project: dict[str, Any], name: str) -> dict[str, Any]:
    file = add_version(admin, project, name, _bambu()).json()
    for _ in range(400):
        found = {one["id"]: one for one in reload(admin, project)["files"]}[file["id"]]
        if found["versions"][-1]["analysis"] == "done":
            return found
        time.sleep(0.05)
    raise AssertionError("never read")


def _complete(admin: Browser, project: dict[str, Any]) -> dict[str, Any]:
    return reload(admin, project)["complete"]


def test_nothing_is_counted_at_first(admin: Browser) -> None:
    """Each file once, and nobody asks for a price while costs are off."""
    project = new_project(admin)
    assert add_version(admin, project).json()["quantity"] == 1
    # A mesh is a part, but only what is sliced says what it takes.
    nothing = {"files": [], "hardware": None, "total": None, "price": None, "currency": None}
    assert _complete(admin, project) == nothing
    _costs(admin)
    assert _complete(admin, project) == {**nothing, "currency": "EUR"}


def test_the_parts_add_up_to_an_object(admin: Browser) -> None:
    """Every sliced file as many times as it is needed, then what is bought."""
    project = new_project(admin)
    arm, base = (_sliced(admin, project, f"{name}.gcode.3mf") for name in ("arm", "base"))
    _count(admin, project, arm, 4)
    _add(admin, project, price=0.05)
    _add(admin, project, name="Magnet", quantity=2)
    _costs(admin)
    # 41.2 g for each, and 2 h 36 min.
    found = _complete(admin, project)
    assert found["files"] == [
        {"file_id": arm["id"], "number": 1, "seconds": 37440, "grams": 164.8, "total": 3.28},
        {"file_id": base["id"], "number": 1, "seconds": 9360, "grams": 41.2, "total": 0.82},
    ]
    # The magnets have no price: they are not worth nothing, one does not know.
    assert (found["hardware"], found["total"], found["price"]) == (0.4, 4.5, None)

    # What is there twice, for two printers for example, counts once.
    _count(admin, project, base, 0)
    found = _complete(admin, project)
    assert ([one["file_id"] for one in found["files"]], found["total"]) == ([arm["id"]], 3.68)

    # The margin is on all of it.
    _costs(admin, margin=50, tax=20)
    found = _complete(admin, project)
    assert (found["total"], found["price"]) == (3.68, 8.84)


def test_the_good_version_is_the_one_that_counts(admin: Browser) -> None:
    """The last one may be a trial."""
    project = new_project(admin)
    file = _sliced(admin, project, "arm.gcode.3mf")
    _sliced(admin, project, "arm.gcode.3mf")
    assert [one["number"] for one in _complete(admin, project)["files"]] == [2]
    path = f"/projects/{project['id']}/files/{file['id']}/good"
    assert admin.send("PUT", path, {"number": 1}).status_code == 200
    assert [one["number"] for one in _complete(admin, project)["files"]] == [1]


def test_an_integration_that_fails_leaves_the_rest(
    admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """How many of each is still known."""
    project = new_project(admin)
    _add(admin, project, price=1)
    _costs(admin)

    def fail(*_args: object) -> None:
        raise IntegrationError(Problem.UNEXPECTED)

    monkeypatch.setattr(Costs, "cost", fail)
    found = _complete(admin, project)
    assert (found["hardware"], found["total"], found["currency"]) == (8, None, None)


def test_hardware_is_corrected_deleted_and_brought_back(admin: Browser) -> None:
    """Like everything else in a project."""
    project = new_project(admin)
    one = _add(admin, project, name="  M3 screw ", price=0.05)
    assert one["name"] == "M3 screw"
    path = f"/projects/{project['id']}/hardware/{one['id']}"
    body = {"name": "M4 screw", "quantity": 3}
    changed = admin.send("PUT", path, body).json()
    assert changed == {**one, **body, "article_id": changed["article_id"], "price": None}
    assert changed["article_id"] != one["article_id"]
    about = {"pack": 1, "reference": "", "link": "", "category": "", "shape": None}
    assert manifest(project)["hardware"] == [{**body, "price": None, **about}]
    assert admin.send("DELETE", path).status_code == 204
    assert (reload(admin, project)["hardware"], manifest(project)["hardware"]) == ([], [])
    (entry,) = admin.send("GET", "/trash").json()
    assert (entry["kind"], entry["title"]) == ("hardware", "M4 screw")
    assert admin.send("POST", f"/trash/{entry['id']}/restore").status_code == 200
    assert reload(admin, project)["hardware"] == [changed]
    # With its project too.
    assert admin.send("DELETE", f"/projects/{project['id']}").status_code == 204
    (entry,) = admin.send("GET", "/trash").json()
    assert admin.send("POST", f"/trash/{entry['id']}/restore").status_code == 200
    assert reload(admin, project)["hardware"] == [changed]


@pytest.mark.parametrize(
    "body",
    [
        {"name": " ", "quantity": 1},
        {"name": "Screw", "quantity": 0},
        {"name": "Screw", "quantity": 1, "price": -1},
    ],
)
def test_hardware_makes_sense(admin: Browser, body: dict[str, Any]) -> None:
    """A line without a name, or without anything to buy, says nothing."""
    project = new_project(admin)
    path = f"/projects/{project['id']}/hardware"
    assert admin.send("POST", path, body).status_code == 422
    assert (
        admin.send("PUT", f"{path}/{uuid.uuid7()}", {"name": "a", "quantity": 1}).status_code == 404
    )


def test_what_was_typed_elsewhere_is_known(admin: Browser, invite: Callable[..., Browser]) -> None:
    """The same thing whatever its case, with its last price, and to every account."""
    lamp, hook = new_project(admin), new_project(admin, "Wall hook")
    _add(admin, lamp, name="M3 screw", price=0.05)
    _add(admin, lamp, name="Bearing 608", price=1.2)
    _add(admin, hook, name="m3 SCREW", price=0.07)
    # Without a price, the one before still says something.
    _add(admin, hook, name="M3 Screw", price=None)
    known = [{"name": "Bearing 608", "price": 1.2}, {"name": "M3 screw", "price": 0.07}]
    assert admin.send("GET", "/hardware").json() == known
    # Twice in one project is once, with both.
    screw, (same,) = reload(admin, lamp)["hardware"][0], reload(admin, hook)["hardware"]
    assert same == {**screw, "id": same["id"], "quantity": 16, "price": 0.07}
    guest = invite("guest")
    assert guest.send("GET", "/hardware").json() == known
    member = {"username": "guest", "role": "viewer"}
    assert admin.send("PUT", f"/projects/{hook['id']}/members", member).status_code == 200
    refused = guest.send("POST", f"/projects/{hook['id']}/hardware", {"name": "a", "quantity": 1})
    assert refused.status_code == 403


def test_a_search_finds_what_needs_a_screw(admin: Browser) -> None:
    """To know where the ones that are left could go."""
    project = new_project(admin, "Wall hook")
    _add(admin, project, name="Vis à tête fraisée M3")
    (hit,) = admin.send("GET", "/search?q=tete M3").json()
    assert (hit["kind"], hit["project"], hit["excerpt"]) == (
        "project",
        "Wall hook",
        "Vis à tête fraisée M3",
    )


def test_a_print_that_makes_several_objects(admin: Browser) -> None:
    """Each one takes its share of the plate. It is that, or several prints for one object."""
    project = new_project(admin)
    file = _sliced(admin, project, "arm.gcode.3mf")
    assert file["yields"] == 1
    _costs(admin, margin=50)
    whole = _complete(admin, project)
    path = f"/projects/{project['id']}/files/{file['id']}"

    def change(**fields: object) -> tuple[int, int]:
        answer = admin.send("PATCH", path, fields)
        assert answer.status_code == 200, answer.text
        return answer.json()["quantity"], answer.json()["yields"]

    assert change(quantity=4) == (4, 1)
    assert change(yields=10) == (1, 10)
    found = _complete(admin, project)
    for key, near in (("seconds", 0.5), ("grams", 0.01), ("total", 0.01)):
        assert found["files"][0][key] == pytest.approx(whole["files"][0][key] / 10, abs=near)
    assert found["total"] == pytest.approx(whole["total"] / 10, abs=0.01)
    assert found["price"] == pytest.approx(whole["price"] / 10, abs=0.01)
    assert change(name="arms.gcode.3mf") == (1, 10)
    assert change(quantity=1) == (1, 10)
    assert change(quantity=1, yields=5) == (1, 5)
    assert change(quantity=0) == (0, 1)
    assert change(yields=1) == (0, 1)
    assert change(quantity=3, yields=1) == (3, 1)
    for wrong in ({"yields": 0}, {"yields": 1000}, {"quantity": 2, "yields": 2}):
        assert admin.send("PATCH", path, wrong).status_code == 422


def test_an_export_keeps_what_a_complete_object_takes(admin: Browser) -> None:
    """Prices included: they are only for who has the archive."""
    project = new_project(admin)
    file = add_version(admin, project, "arm.stl", CUBE).json()
    _count(admin, project, file, 4)
    ten = add_version(admin, project, "ten.stl", CUBE).json()
    path = f"/projects/{project['id']}/files/{ten['id']}"
    assert admin.send("PATCH", path, {"yields": 10}).status_code == 200
    _add(admin, project, price=0.05)
    content = admin.send_raw(f"/projects/{project['id']}/export").content
    waiting = get_settings().library_dir / "_import"
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        archive.extractall(waiting)
    name = "desk-lamp"
    started = admin.send("POST", "/imports", {"name": name, "title": "Copy"})
    assert started.status_code == 202, started.text
    job: dict[str, Any] = {}
    for _ in range(400):
        job = admin.send("GET", "/imports").json()[0]["job"]
        if job["state"] == "done":
            break
        time.sleep(0.05)
    copy = reload(admin, {"id": job["project_id"]})
    counted = {one["name"]: (one["quantity"], one["yields"]) for one in copy["files"]}
    assert counted == {"arm.stl": (4, 1), "ten.stl": (1, 10)}
    assert [(one["name"], one["quantity"], one["price"]) for one in copy["hardware"]] == [
        ("M3 screw", 8, 0.05)
    ]


def test_a_public_page_says_nothing_of_prices(admin: Browser) -> None:
    """Neither the hardware nor what it costs are for visitors."""
    project = new_project(admin)
    add_version(admin, project)
    _add(admin, project, name="Secret screw", price=0.05)
    _costs(admin)
    allow_sharing()
    share = admin.send("POST", f"/projects/{project['id']}/shares", {})
    assert share.status_code == 201, share.text
    answer = admin.http.get(f"{share.json()['path']}/data")
    assert answer.json()["title"] == project["title"]
    assert "Secret screw" not in answer.text
