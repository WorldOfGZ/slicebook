"""What failed on a plate, and what the prints of a project made of it (docs/adr/0038)."""

import io
import time
import zipfile
from typing import Any

import httpx2
import pytest
from conftest import Browser
from library import add_version, manifest, new_project, plate_of, reload
from metadata.test_readers import _bambu
from sqlalchemy import update

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models import Analysis, FileVersion
from slicebook.services import analysis

BODY = (("chest", 60), ("legs", 60), ("hips", 40), ("arms", 40))
CHEST, LEGS, HIPS, ARMS = (
    f"{name.upper()}.STL_ID_{at}_COPY_0" for at, (name, _) in enumerate(BODY)
)


@pytest.fixture(autouse=True)
def costs(admin: Browser) -> None:
    """Only the filament counts: a gram costs 10 cents."""
    body = {"enabled": True, "settings": {"filament_price": 100}}
    assert admin.send("PUT", "/integrations/cost", body).status_code == 200


def _sliced(
    admin: Browser, project: dict[str, Any], name: str, content: bytes, **fields: object
) -> dict[str, Any]:
    file = add_version(admin, project, name, content).json()
    found: dict[str, Any] = {}
    for _ in range(400):
        found = {one["id"]: one for one in reload(admin, project)["files"]}[file["id"]]
        if found["versions"][-1]["analysis"] == "done":
            break
        time.sleep(0.05)
    if fields:
        path = f"/projects/{project['id']}/files/{file['id']}"
        assert admin.send("PATCH", path, fields).status_code == 200
    return found


def _write(
    admin: Browser,
    project: dict[str, Any],
    file: dict[str, Any],
    grams: float,
    result: str = "success",
    **fields: object,
) -> httpx2.Response:
    body = {
        "result": result,
        "version": {"file_id": file["id"], "number": file["versions"][-1]["number"]},
        "grams": grams,
        **fields,
    }
    return admin.send("POST", f"/projects/{project['id']}/prints", body)


def _made(admin: Browser, project: dict[str, Any]) -> tuple[int, float | None] | None:
    made = reload(admin, project)["made"]
    if made is None:
        return None
    assert made["currency"] == "EUR"
    return made["objects"], made["each"]


def _quantities(admin: Browser, project: dict[str, Any]) -> dict[str, int]:
    return {one["name"]: one["quantity"] for one in reload(admin, project)["files"]}


def test_what_failed_is_told_apart(admin: Browser) -> None:
    """The printer stopped one object of four after 20 g, and went on with the others."""
    project = new_project(admin)
    file = _sliced(admin, project, "chest.gcode", plate_of(*BODY))
    failed = {"cause": "adhesion", "failed_pieces": [HIPS, HIPS], "lost": 20}
    answer = _write(admin, project, file, 180, "partial", **failed)
    assert answer.status_code == 201, answer.text
    written = answer.json()
    assert written["failed_pieces"] == [{"label": HIPS, "name": "hips"}]
    assert (written["lost"], written["cost"]["total"], written["lost_cost"]) == (20, 18, 2)

    # Nothing is made up, and nothing more than the whole is lost.
    assert _write(admin, project, file, 180, "partial", failed_pieces=["X"]).status_code == 404
    assert _write(admin, project, file, 180, "partial", lost=-1).status_code == 422
    path = f"/projects/{project['id']}/prints/{written['id']}"
    version = {"file_id": file["id"], "number": 1}
    body = {"result": "partial", "version": version, "grams": 180}
    changed = admin.send("PUT", path, {**body, "failed_pieces": [HIPS, ARMS], "lost": 500}).json()
    assert ([one["name"] for one in changed["failed_pieces"]], changed["lost"]) == (
        ["hips", "arms"],
        180,
    )
    # Nobody says how much: all of it is lost, as for a print that failed.
    unknown = admin.send("PUT", path, body).json()
    assert (unknown["failed_pieces"], unknown["lost"], unknown["lost_cost"]) == ([], None, 18)
    for result, lost in (("failed", 18), ("success", 0)):
        other = admin.send("PUT", path, {**body, **failed, "result": result}).json()
        assert (other["failed_pieces"], other["lost"], other["lost_cost"]) == ([], None, lost)


def test_what_failed_outlives_its_file(admin: Browser) -> None:
    """Its names stay with the print, which can still be corrected."""
    project = new_project(admin)
    file = _sliced(admin, project, "chest.gcode", plate_of(*BODY))
    failed = {"failed_pieces": [HIPS], "lost": 20}
    written = _write(admin, project, file, 180, "partial", **failed).json()
    admin.send("DELETE", f"/projects/{project['id']}/files/{file['id']}")
    path = f"/projects/{project['id']}/prints/{written['id']}"
    body = {"result": "partial", "grams": 180, "lost": 10, "failed_pieces": [HIPS]}
    changed = admin.send("PUT", path, body).json()
    assert (changed["version"], changed["file_name"]) == (None, "chest.gcode")
    assert (changed["failed_pieces"], changed["lost_cost"]) == (
        [{"label": HIPS, "name": "hips"}],
        1,
    )
    assert admin.send("PUT", path, {**body, "failed_pieces": [ARMS]}).status_code == 404
    # Nothing says any more what an object is made of.
    assert _made(admin, project) is None


def test_a_part_that_is_printed_again_completes_the_object(admin: Browser) -> None:
    """The file that prints it alone is not one more part."""
    project = new_project(admin)
    chest = _sliced(admin, project, "chest.gcode", plate_of(*BODY))
    assert _made(admin, project) is None
    failed = {"failed_pieces": [HIPS], "lost": 20}
    _write(admin, project, chest, 180, "partial", **failed)
    assert _made(admin, project) == (0, None)
    hips = _sliced(admin, project, "hips.gcode", plate_of(("hips", 50)))
    assert _quantities(admin, project) == {"chest.gcode": 1, "hips.gcode": 0}
    _write(admin, project, hips, 50)
    # 18 for the plate and 5 for the hips.
    assert _made(admin, project) == (1, 23)


def test_ten_objects_do_not_make_an_expensive_one(admin: Browser) -> None:
    """Printed in a row, with one that failed in part."""
    project = new_project(admin)
    chest = _sliced(admin, project, "chest.gcode", plate_of(*BODY))
    hips = _sliced(admin, project, "hips.gcode", plate_of(("hips", 50)))
    for _ in range(9):
        _write(admin, project, chest, 200)
    assert _made(admin, project) == (9, 20)
    _write(admin, project, chest, 180, "partial", failed_pieces=[HIPS], lost=20)
    # Its three good objects wait: 16 of its 18, and the 2 that are lost are shared by the nine.
    assert _made(admin, project) == (9, 20.22)
    _write(admin, project, hips, 50)
    assert _made(admin, project) == (10, 20.3)
    # A second one, for later.
    _write(admin, project, hips, 50)
    assert _made(admin, project) == (10, 20.3)
    # One that failed whole.
    _write(admin, project, chest, 100, "failed")
    assert _made(admin, project) == (10, 21.3)


def test_two_plates_that_each_miss_something(admin: Browser) -> None:
    """What is good on one completes the other."""
    project = new_project(admin)
    chest = _sliced(admin, project, "chest.gcode", plate_of(*BODY))
    _write(admin, project, chest, 200, "partial", failed_pieces=[HIPS], lost=40)
    assert _made(admin, project) == (0, None)
    _write(admin, project, chest, 200, "partial", failed_pieces=[ARMS], lost=40)
    # 40 in all, of which a chest and its legs wait.
    assert _made(admin, project) == (1, 28)


def test_an_object_of_several_files(admin: Browser) -> None:
    """Four wheels for a body. Their names are not known: a whole plate counts."""
    project = new_project(admin)
    body = _sliced(admin, project, "body.gcode", plate_of(("body", 100)))
    wheel = _sliced(admin, project, "wheel.gcode.3mf", _bambu(), quantity=4)
    for _ in range(10):
        _write(admin, project, body, 100)
    assert _made(admin, project) == (0, None)
    for _ in range(5):
        _write(admin, project, wheel, 41.2)
    # The nine other bodies and the fifth wheel wait.
    assert _made(admin, project) == (1, 26.48)
    # Nobody knows what is good on it: it completes nothing.
    for _ in range(3):
        _write(admin, project, wheel, 41.2, "partial", lost=20)
    assert _made(admin, project) == (1, 38.84)


def test_plates_of_a_single_file(admin: Browser) -> None:
    """Each one is a part. Without saying which one, a print is all of them."""
    project = new_project(admin)
    two = b"""<config><plate><metadata key="index" value="1"/><metadata key="weight" value="10"/>
    </plate><plate><metadata key="index" value="2"/><metadata key="weight" value="30"/></plate>
    </config>"""
    file = _sliced(admin, project, "box.gcode.3mf", _bambu(**{"Metadata/slice_info.config": two}))
    _write(admin, project, file, 10, plate=1)
    assert _made(admin, project) == (0, None)
    _write(admin, project, file, 30, plate=2)
    assert _made(admin, project) == (1, 4)
    _write(admin, project, file, 40)
    assert _made(admin, project) == (2, 4)


def test_prints_that_say_nothing_of_the_object(admin: Browser) -> None:
    """A test of another file, one of no file, and one that has no price."""
    project = new_project(admin)
    clip = _sliced(admin, project, "clip.gcode", plate_of(("clip", 10)))
    tower = _sliced(admin, project, "tower.gcode", plate_of(("tower", 90)), quantity=0)
    _write(admin, project, clip, 10)
    _write(admin, project, tower, 90)
    admin.send("POST", f"/projects/{project['id']}/prints", {"result": "failed", "grams": 50})
    assert _made(admin, project) == (1, 1)
    assert admin.send("PUT", "/integrations/cost", {"enabled": False}).status_code == 200
    _write(admin, project, clip, 10)
    assert _made(admin, project) is None
    assert {one["lost_cost"] for one in reload(admin, project)["prints"]} == {None}
    # Another currency does not add up with the first one, and the last one is the one of today.
    settings = {"filament_price": 100, "currency": "USD"}
    admin.send("PUT", "/integrations/cost", {"enabled": True, "settings": settings})
    _write(admin, project, clip, 20)
    assert reload(admin, project)["made"] == {"objects": 1, "each": 2, "currency": "USD"}


def test_a_new_version_makes_the_same_part(admin: Browser) -> None:
    """Under another name: people correct their model between two prints."""
    project = new_project(admin)
    first = _sliced(admin, project, "arm.gcode", plate_of(("arm", 10), ("pin", 10)))
    _write(admin, project, first, 20)
    second = _sliced(admin, project, "arm.gcode", plate_of(("arm better", 20), ("pin", 10)))
    _write(admin, project, second, 30)
    assert _made(admin, project) == (2, 2.5)


def test_when_a_file_only_prints_again_what_is_there(admin: Browser) -> None:
    """Whichever comes first, and only while its names leave no doubt."""
    project = new_project(admin)
    _sliced(admin, project, "wheel.gcode", plate_of(("wheel", 10)))
    _sliced(admin, project, "all.gcode", plate_of(("wheel", 10), ("body", 90)))
    # The same plate for another printer: people say which one counts.
    _sliced(admin, project, "all again.gcode", plate_of(("wheel", 10), ("body", 90)))
    _sliced(admin, project, "two.gcode", plate_of(("wheel", 10), ("wheel", 10)))
    _sliced(admin, project, "other.gcode", plate_of(("Body", 10), ("cube", 10)))
    _sliced(admin, project, "cube.gcode", plate_of(("cube", 10)))
    _sliced(admin, project, "pins.gcode", plate_of(("pin", 1)), quantity=2)
    _sliced(admin, project, "pinned.gcode", plate_of(("pin", 1), ("lid", 9)))
    assert _quantities(admin, project) == {
        "wheel.gcode": 0,
        "all.gcode": 1,
        "all again.gcode": 1,
        "two.gcode": 1,
        "other.gcode": 1,
        # A name that programs give when nobody did.
        "cube.gcode": 1,
        # Someone counted.
        "pins.gcode": 2,
        "pinned.gcode": 1,
    }
    # What someone says stays, also when the file changes or is read again.
    wheel = next(one for one in reload(admin, project)["files"] if one["name"] == "wheel.gcode")
    path = f"/projects/{project['id']}/files/{wheel['id']}"
    admin.send("PATCH", path, {"quantity": 3})
    _sliced(admin, project, "wheel.gcode", plate_of(("wheel", 12)))
    with open_database() as db:
        db.execute(update(FileVersion).values(analysis=Analysis.PENDING))
        db.commit()
        while analysis.read_next(db):
            pass
    assert _quantities(admin, project)["wheel.gcode"] == 3


def test_a_plate_that_makes_several_objects(admin: Browser) -> None:
    """Ten times the same figure: each one that is good is an object."""
    project = new_project(admin)
    ten = _sliced(admin, project, "ten.gcode", plate_of(*[("figure", 10)] * 10))
    _write(admin, project, ten, 100)
    # Unless someone says otherwise, the plate is the object.
    assert _made(admin, project) == (1, 10)
    path = f"/projects/{project['id']}/files/{ten['id']}"
    assert admin.send("PATCH", path, {"yields": 10}).status_code == 200
    assert _made(admin, project) == (10, 1)
    failed = [f"FIGURE.STL_ID_{at}_COPY_0" for at in (2, 7)]
    _write(admin, project, ten, 100, "partial", failed_pieces=failed, lost=20)
    # 20 for both plates, and 18 good figures: the two that failed are paid by the others.
    assert _made(admin, project) == (18, 1.11)
    # One that is printed alone makes one more, and is not another part.
    alone = _sliced(admin, project, "figure.gcode", plate_of(("figure", 12)))
    assert _quantities(admin, project) == {"ten.gcode": 1, "figure.gcode": 0}
    _write(admin, project, alone, 12)
    assert _made(admin, project) == (19, 1.12)
    _write(admin, project, ten, 100, "failed")
    assert _made(admin, project) == (19, 1.64)


def test_several_objects_whose_names_differ(admin: Browser) -> None:
    """They came from as many files: any of them makes an object."""
    project = new_project(admin)
    names = [f"moon {at}" for at in range(6)]
    plate = _sliced(
        admin, project, "moons.gcode", plate_of(*[(name, 10) for name in names]), yields=6
    )
    failed = ["MOON_1.STL_ID_1_COPY_0", "MOON_4.STL_ID_4_COPY_0"]
    _write(admin, project, plate, 60, "partial", failed_pieces=failed, lost=20)
    assert _made(admin, project) == (4, 1.5)
    # The same one twice is still two of them.
    again = _sliced(admin, project, "moon.gcode", plate_of(("moon 1", 10)))
    assert _quantities(admin, project)["moon.gcode"] == 0
    for _ in range(2):
        _write(admin, project, again, 10)
    assert _made(admin, project) == (6, 1.33)

    # Three pairs: two halves that are missing may be of the same pair, or not. Nobody says more.
    path = f"/projects/{project['id']}/files/{plate['id']}"
    admin.send("PATCH", path, {"yields": 3})
    assert _made(admin, project) == (3, 2.67)
    # Two and a half: the third one waits for its other half.
    _write(admin, project, again, 10)
    assert _made(admin, project) == (3, 2.67)


def test_several_objects_that_take_other_parts(admin: Browser) -> None:
    """Ten bases on a plate, and a body each. The names of the bases are not known."""
    project = new_project(admin)
    bases = _sliced(admin, project, "bases.gcode.3mf", _bambu(), yields=10)
    body = _sliced(admin, project, "body.gcode", plate_of(("body", 100)))
    _write(admin, project, bases, 40)
    assert _made(admin, project) == (0, None)
    for _ in range(3):
        _write(admin, project, body, 100)
    # 10 for a body, 0.4 for its base. The seven other bases wait.
    assert _made(admin, project) == (3, 10.4)


def test_hundreds_of_objects(admin: Browser) -> None:
    """The most that a plate can say."""
    project = new_project(admin)
    beads = _sliced(admin, project, "beads.gcode.3mf", _bambu(), yields=999)
    for _ in range(3):
        _write(admin, project, beads, 999)
    assert _made(admin, project) == (2997, 0.1)


def test_an_export_keeps_what_failed(admin: Browser) -> None:
    """And the trash too."""
    project = new_project(admin)
    file = _sliced(admin, project, "chest.gcode", plate_of(*BODY))
    failed = {"failed_pieces": [HIPS], "lost": 20}
    written = _write(admin, project, file, 180, "partial", **failed).json()
    (kept,) = manifest(project)["prints"]
    assert (kept["failed_pieces"], kept["lost"]) == ([{"label": HIPS, "name": "hips"}], 20)

    path = f"/projects/{project['id']}/prints/{written['id']}"
    assert admin.send("DELETE", path).status_code == 204
    (entry,) = admin.send("GET", "/trash").json()
    assert admin.send("POST", f"/trash/{entry['id']}/restore").status_code in {200, 204}
    assert reload(admin, project)["prints"] == [written]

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
    assert (copy["failed_pieces"], copy["lost_cost"]) == (written["failed_pieces"], 2)
