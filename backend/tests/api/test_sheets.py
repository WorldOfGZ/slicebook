"""What is left to print and to buy for some objects of a project, with boxes to tick."""

import time
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from conftest import Browser
from library import CUBE, TALLER, add_version, manifest, new_project, plate_of, reload
from metadata.test_readers import PARTS, _bambu
from sqlalchemy import select

from slicebook.core.database import open_database
from slicebook.models import Sheet, User

# A project of a slicer before it is sliced: an arm on its first plate, and nothing on the second.
_PROJECT = _bambu(**{"Metadata/slice_info.config": None})
_BOTH = PARTS.replace(
    '<metadata key="plater_name" value=""/>',
    '<metadata key="plater_name" value=""/>'
    '<model_instance><metadata key="object_id" value="2"/></model_instance>',
)
_TWO_PLATES = {"Metadata/slice_info.config": None, "Metadata/model_settings.config": _BOTH.encode()}


def _read(admin: Browser, project: dict[str, Any], name: str, content: bytes) -> dict[str, Any]:
    """Add a file, and wait until the server has read what it says."""
    file = add_version(admin, project, name, content).json()
    for _ in range(400):
        found = {one["id"]: one for one in reload(admin, project)["files"]}[file["id"]]
        if found["versions"][-1]["analysis"] != "pending":
            return found
        time.sleep(0.05)
    raise AssertionError("never read")


def _part(
    admin: Browser, project: dict[str, Any], file: dict[str, Any], quantity: int, yields: int = 1
) -> None:
    body = {"quantity": quantity, "yields": yields}
    path = f"/projects/{project['id']}/files/{file['id']}"
    assert admin.send("PATCH", path, body).status_code == 200


def _sheet(browser: Browser, project: dict[str, Any]) -> dict[str, Any]:
    answer = browser.send("GET", f"/projects/{project['id']}/sheet")
    assert answer.status_code == 200, answer.text
    return answer.json()


def _put(browser: Browser, project: dict[str, Any], what: str = "", **body: object) -> Any:
    return browser.send("PUT", f"/projects/{project['id']}/sheet{what}", body)


def _tick(
    browser: Browser, project: dict[str, Any], file: dict[str, Any], box: int, **more: object
) -> httpx2.Response:
    body = {"file_id": file["id"], "box": box, "ticked": True, **more}
    return _put(browser, project, "/prints", **body)


def _boxes(browser: Browser, project: dict[str, Any]) -> list[tuple[int, list[int], int]]:
    found = _sheet(browser, project)["prints"]
    return [(one["needed"], one["ticked"], one["noted"]) for one in found]


def _named(browser: Browser, project: dict[str, Any]) -> list[tuple[str, int | None]]:
    names = {one["id"]: one["name"] for one in reload(browser, project)["files"]}
    return [(names[one["file_id"]], one["plate"]) for one in _sheet(browser, project)["prints"]]


def _print(
    browser: Browser, project: dict[str, Any], file: dict[str, Any], **more: object
) -> dict[str, Any]:
    body = {"result": "success", "version": {"file_id": file["id"], "number": 1}, **more}
    answer = browser.send("POST", f"/projects/{project['id']}/prints", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def _screws(admin: Browser, project: dict[str, Any], quantity: int = 4) -> dict[str, Any]:
    body = {"name": "M3 x 12 screw", "quantity": quantity}
    return admin.send("POST", f"/projects/{project['id']}/hardware", body).json()


def test_it_is_the_parts_list_so_many_times(admin: Browser) -> None:
    """A print that makes several objects is not needed once for each of them."""
    project = new_project(admin)
    assert _sheet(admin, project) == {"objects": 1, "prints": [], "articles": [], "filaments": []}
    arm = _read(admin, project, "arm.gcode", plate_of(("arm", 40)))
    rings = _read(admin, project, "rings.gcode", plate_of(("ring", 5), ("ring", 5)))
    jig = _read(admin, project, "jig.gcode", plate_of(("jig", 5)))
    _part(admin, project, arm, 2)
    _part(admin, project, rings, 1, yields=2)
    _part(admin, project, jig, 0)
    screws = _screws(admin, project)

    line = {"file_id": arm["id"], "number": 1, "plate": None, "ticked": [], "noted": 0}
    found = _sheet(admin, project)
    assert found["prints"] == [
        {**line, "needed": 2},
        {**line, "file_id": rings["id"], "needed": 1},
    ]
    assert found["articles"] == [
        {"hardware_id": screws["id"], "shape": "box", "needed": 4, "have": 0}
    ]

    answer = _put(admin, project, objects=3)
    assert answer.status_code == 200, answer.text
    assert answer.json() == _sheet(admin, project)
    assert [one["needed"] for one in answer.json()["prints"]] == [6, 2]
    assert answer.json()["articles"][0]["needed"] == 12
    for wrong in (0, 100):
        assert _put(admin, project, objects=wrong).status_code == 422


def test_an_article_looks_like_its_category(admin: Browser) -> None:
    """The interface draws it from that."""
    project = new_project(admin)
    body = {"name": "M3 x 12", "category": "Screws", "shape": "screw"}
    article = admin.send("POST", "/articles", body).json()
    path = f"/projects/{project['id']}/articles"
    assert admin.send("POST", path, [{"article_id": article["id"], "quantity": 1}]).is_success
    assert _sheet(admin, project)["articles"][0]["shape"] == "screw"


def test_a_box_is_ticked_and_unticked(admin: Browser) -> None:
    """Any of them, in any order, and twice the same is once."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    _part(admin, project, file, 4)
    for box in (3, 1, 3):
        assert _tick(admin, project, file, box).status_code == 200
    assert _boxes(admin, project) == [(4, [1, 3], 0)]
    assert _tick(admin, project, file, 1, ticked=False).json()["prints"][0]["ticked"] == [3]
    assert _tick(admin, project, file, 2, ticked=False).json()["prints"][0]["ticked"] == [3]
    # What is printed is printed, whatever the number of its box.
    _part(admin, project, file, 2)
    assert _boxes(admin, project) == [(2, [1], 0)]
    _part(admin, project, file, 4)
    assert _boxes(admin, project) == [(4, [3], 0)]

    assert _tick(admin, project, file, 5).status_code == 404
    assert _tick(admin, project, file, 0).status_code == 422
    assert _tick(admin, project, file, 1, plate=1).status_code == 404
    assert _tick(admin, project, {"id": project["id"]}, 1).status_code == 404


def test_a_new_version_goes_on_with_the_same_boxes(admin: Browser) -> None:
    """And a file that comes back from the trash finds them."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    _tick(admin, project, file, 1)
    add_version(admin, project, content=TALLER, file_id=file["id"])
    (line,) = _sheet(admin, project)["prints"]
    assert (line["number"], line["ticked"]) == (2, [1])
    path = f"/projects/{project['id']}/files/{file['id']}"
    assert admin.send("DELETE", path).status_code == 204
    assert _boxes(admin, project) == []
    entry = admin.send("GET", "/trash").json()[0]
    assert admin.send("POST", f"/trash/{entry['id']}/restore").is_success
    assert _boxes(admin, project) == [(1, [1], 0)]


def test_a_good_print_of_the_journal_ticks_a_box(admin: Browser) -> None:
    """One that failed is still to be printed. Taking it out of the journal takes its mark away."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    _part(admin, project, file, 3)
    for result in ("failed", "partial"):
        _print(admin, project, file, result=result)
    assert admin.send("POST", f"/projects/{project['id']}/prints", {"result": "success"}).is_success
    assert _boxes(admin, project) == [(3, [], 0)]
    first = _print(admin, project, file, printed_at="2026-01-02T10:00:00Z")
    assert _boxes(admin, project) == [(3, [1], 1)]
    for _ in range(3):
        _print(admin, project, file)
    assert _boxes(admin, project) == [(3, [1, 2, 3], 3)]
    _part(admin, project, file, 4)
    path = f"/projects/{project['id']}/prints/{first['id']}"
    assert admin.send("DELETE", path).status_code == 204
    assert _boxes(admin, project) == [(4, [1, 2, 3], 3)]


def test_a_print_that_is_ticked_then_written_down_counts_once(admin: Browser) -> None:
    """People tick next to the printer, and fill the journal in the evening."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    _part(admin, project, file, 4)
    _tick(admin, project, file, 2)
    _print(admin, project, file)
    assert _boxes(admin, project) == [(4, [2], 1)]
    _print(admin, project, file)
    assert _boxes(admin, project) == [(4, [1, 2], 2)]
    _tick(admin, project, file, 4)
    assert _boxes(admin, project) == [(4, [1, 2, 4], 2)]


def test_a_box_of_the_journal_can_be_unticked(admin: Browser) -> None:
    """It was for something else, or it broke. The next print ticks a box again."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    _part(admin, project, file, 3)
    for _ in range(2):
        _print(admin, project, file)
    _tick(admin, project, file, 1, ticked=False)
    assert _boxes(admin, project) == [(3, [2], 1)]
    _tick(admin, project, file, 2, ticked=False)
    assert _boxes(admin, project) == [(3, [], 0)]
    _print(admin, project, file)
    assert _boxes(admin, project) == [(3, [1], 1)]
    assert len(reload(admin, project)["prints"]) == 3


def test_without_a_journal_boxes_are_ticked_by_hand(admin: Browser) -> None:
    """What was written down before it was switched off says nothing any more."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    _part(admin, project, file, 2)
    _print(admin, project, file)
    settings = admin.send("GET", "/settings").json()["settings"]
    admin.send("PUT", "/settings", {**settings, "print_journal": False})
    assert _boxes(admin, project) == [(2, [], 0)]
    assert _tick(admin, project, file, 2).status_code == 200
    assert _boxes(admin, project) == [(2, [2], 0)]


def test_what_one_has_is_a_number(admin: Browser) -> None:
    """Enough for two objects is not enough for three, and is again for two."""
    project = new_project(admin)
    screws = _screws(admin, project)
    _put(admin, project, objects=2)
    path = f"/articles/{screws['id']}"
    answer = _put(admin, project, path, have=8)
    assert answer.status_code == 200, answer.text
    for objects, needed in ((3, 12), (2, 8)):
        _put(admin, project, objects=objects)
        (line,) = _sheet(admin, project)["articles"]
        assert (line["needed"], line["have"]) == (needed, 8)
    _put(admin, project, path, have=0)
    assert _sheet(admin, project)["articles"][0]["have"] == 0
    assert _put(admin, project, path, have=-1).status_code == 422
    assert _put(admin, project, f"/articles/{project['id']}", have=1).status_code == 404

    # Of a filament that the spools lack.
    _put(admin, project, "/filaments", filament="PETG #3b4147", grams=18)
    assert _sheet(admin, project)["filaments"] == [{"filament": "PETG #3b4147", "grams": 18}]
    _put(admin, project, "/filaments", filament="PETG #3b4147", grams=0)
    assert _sheet(admin, project)["filaments"] == []
    assert _put(admin, project, "/filaments", filament=" ", grams=1).status_code == 422


def test_everything_is_unticked_for_the_next_objects(admin: Browser) -> None:
    """The journal stays, and only what is printed from now on counts."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    screws = _screws(admin, project)
    _put(admin, project, objects=2)
    _print(admin, project, file)
    _tick(admin, project, file, 2)
    _put(admin, project, f"/articles/{screws['id']}", have=8)
    _put(admin, project, "/filaments", filament="PLA", grams=18)
    path = f"/projects/{project['id']}/sheet/ticks"
    assert admin.send("DELETE", path).status_code == 204
    found = _sheet(admin, project)
    assert (found["objects"], found["filaments"], found["articles"][0]["have"]) == (2, [], 0)
    assert _boxes(admin, project) == [(2, [], 0)]
    assert len(reload(admin, project)["prints"]) == 1
    # Written down now, and printed for the objects of before.
    _print(admin, project, file, printed_at="2026-01-02T10:00:00Z")
    assert _boxes(admin, project) == [(2, [], 0)]
    _print(admin, project, file)
    assert _boxes(admin, project) == [(2, [1], 1)]


def test_each_plate_is_a_line(admin: Browser) -> None:
    """A printer gets them one by one, and those that are not sliced are left out."""
    project = new_project(admin)
    whole = _read(admin, project, "lamp.3mf", _bambu(**_TWO_PLATES))
    assert _named(admin, project) == [("lamp.3mf", 1), ("lamp.3mf", 2)]
    _tick(admin, project, whole, 1, plate=2)
    assert _boxes(admin, project) == [(1, [], 0), (1, [1], 0)]
    # Nobody knows which one it was.
    _print(admin, project, whole)
    assert _boxes(admin, project) == [(1, [], 0), (1, [1], 0)]
    _print(admin, project, whole, plate=1)
    assert _boxes(admin, project) == [(1, [1], 1), (1, [1], 0)]
    assert _tick(admin, project, whole, 1).status_code == 404

    # Once it is sliced, only the sliced file is to be printed, and it has one plate that is.
    _read(admin, project, "lamp.gcode.3mf", _bambu())
    assert _named(admin, project) == [("lamp.gcode.3mf", 1)]


def test_a_mesh_waits_until_something_sliced_stands_for_it(admin: Browser) -> None:
    """By what it was made from, by its name, or by the name of an object on a plate."""
    project = new_project(admin)
    for at, name in enumerate(("arm.stl", "base.stl", "shade.stl", "foot.stl")):
        add_version(admin, project, name, CUBE + b"\n" * at)
    add_version(admin, project, "arm.step", b"ISO-10303-21;")
    add_version(admin, project, "leaflet.pdf", b"%PDF-1.7")
    meshes = [("arm.stl", None), ("base.stl", None), ("shade.stl", None), ("foot.stl", None)]
    assert _named(admin, project) == meshes

    _read(admin, project, "arm_PLA_1h0m.gcode", plate_of(("Body", 40)))
    sliced = [("arm_PLA_1h0m.gcode", None)]
    assert _named(admin, project) == [*sliced, *meshes[1:]]
    _read(admin, project, "plate.gcode", plate_of(("base", 40), ("screwdriver", 2)))
    sliced.append(("plate.gcode", None))
    assert _named(admin, project) == [*sliced, *meshes[2:]]
    last = _read(admin, project, "big.gcode", plate_of(("Body 2", 40)))
    shade = next(one for one in reload(admin, project)["files"] if one["name"] == "shade.stl")
    path = f"/projects/{project['id']}/files/{last['id']}/versions/1/sources"
    body = {"sources": [{"file_id": shade["id"], "number": 1}]}
    assert admin.send("PUT", path, body).status_code == 200
    sliced.append(("big.gcode", None))
    assert _named(admin, project) == [*sliced, meshes[3]]

    # A test is no part of the object: what it was made from is still to be sliced.
    _part(admin, project, last, 0)
    assert _named(admin, project) == [*sliced[:2], *meshes[2:]]


def test_the_project_of_a_slicer_stands_for_its_meshes(admin: Browser) -> None:
    """Whichever came first. A plate without anything on it is not to be printed."""
    project = new_project(admin)
    add_version(admin, project, "arm.stl", CUBE)
    add_version(admin, project, "base.stl", TALLER)
    _read(admin, project, "lamp.3mf", _PROJECT)
    assert _named(admin, project) == [("base.stl", None), ("lamp.3mf", 1)]


@pytest.mark.parametrize(
    ("printed", "ticked"),
    [
        # The same plate for another printer.
        (("arm", 38), [1]),
        (("shade", 38), []),
        # A name that every program gives says nothing.
        (("cube", 38), []),
    ],
)
def test_another_file_that_makes_the_same_ticks_the_box(
    admin: Browser, printed: tuple[str, float], ticked: list[int]
) -> None:
    """Whoever has two printers has two files, and one of them counts."""
    project = new_project(admin)
    _read(admin, project, "voron.gcode", plate_of(("arm", 40)))
    other = _read(admin, project, "mini.gcode", plate_of(printed, printer="A1 mini"))
    _part(admin, project, other, 0)
    _print(admin, project, other)
    assert _boxes(admin, project) == [(1, ticked, len(ticked))]


def test_people_of_the_project_share_it(admin: Browser, invite: Callable[..., Browser]) -> None:
    """Whoever can only look sees it, and ticks nothing."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    screws = _screws(admin, project)
    guest = invite("guest")
    assert guest.send("GET", f"/projects/{project['id']}/sheet").status_code == 404
    member = {"username": "guest", "role": "viewer"}
    admin.send("PUT", f"/projects/{project['id']}/members", member)
    _tick(admin, project, file, 1)
    assert _boxes(guest, project) == [(1, [1], 0)]
    refused = (
        _tick(guest, project, file, 1),
        _put(guest, project, objects=2),
        _put(guest, project, f"/articles/{screws['id']}", have=4),
        _put(guest, project, "/filaments", filament="PLA", grams=1),
        guest.send("DELETE", f"/projects/{project['id']}/sheet/ticks"),
    )
    assert [one.status_code for one in refused] == [403] * 5
    member["role"] = "editor"
    admin.send("PUT", f"/projects/{project['id']}/members", member)
    assert _tick(guest, project, file, 1, ticked=False).status_code == 200
    assert _boxes(admin, project) == [(1, [], 0)]


def test_ticking_does_not_change_the_project(admin: Browser) -> None:
    """It keeps its place in the list, and the library says nothing of what someone is making."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    before, written = reload(admin, project)["updated_at"], manifest(project)
    _put(admin, project, objects=2)
    _tick(admin, project, file, 1)
    assert reload(admin, project)["updated_at"] == before
    assert manifest(project) == written


def test_nobody_is_named(admin: Browser) -> None:
    """Whoever reads the database learns what is ticked, and not by whom."""
    project = new_project(admin)
    file = add_version(admin, project).json()
    _put(admin, project, objects=2)
    _tick(admin, project, file, 1)
    with open_database() as db:
        kept = vars(db.scalars(select(Sheet)).one())
        assert kept["prints"]
        assert not any(str(person) in str(kept) for person in db.scalars(select(User.id)))
