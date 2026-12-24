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
from sqlalchemy import select, update

from slicebook.core.config import get_settings
from slicebook.core.database import open_database
from slicebook.models import Analysis, FileVersion, ProjectFile
from slicebook.services import analysis

BODY = (("chest", 60), ("legs", 60), ("hips", 40), ("arms", 40))
CHEST, LEGS, HIPS, ARMS = (
    f"{name.upper()}.STL_ID_{at}_COPY_0" for at, (name, _) in enumerate(BODY)
)


@pytest.fixture(autouse=True)
def costs(admin: Browser) -> None:
    """Only the filament counts: a gram costs 10 cents."""
    _count(admin)


def _count(admin: Browser, *, enabled: bool = True) -> None:
    body = {"enabled": enabled, "settings": {"filament_price": 100}}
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
    grams: float | None,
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


def _missing(admin: Browser, project: dict[str, Any]) -> list[tuple[str | None, str, int | None]]:
    made = reload(admin, project)["made"]
    return [(one["name"], one["file"], one["plate"]) for one in made["missing"]]


def _project(*plates: tuple[str, ...]) -> bytes:
    """The project of a slicer with these objects on each plate, before it is sliced."""
    names = [name for plate in plates for name in plate]
    objects = "".join(
        f'<object id="{at}"><metadata key="name" value="{name}.stl"/></object>'
        for at, name in enumerate(names, 1)
    )
    found, told = "", 0
    for number, plate in enumerate(plates, 1):
        ids = range(told + 1, told + len(plate) + 1)
        found += f'<plate><metadata key="plater_id" value="{number}"/>'
        for at in ids:
            found += f'<model_instance><metadata key="object_id" value="{at}"/></model_instance>'
        found, told = f"{found}</plate>", told + len(plate)
    config = f"<config>{objects}{found}</config>".encode()
    return _bambu(**{"Metadata/model_settings.config": config, "Metadata/slice_info.config": None})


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


def test_a_part_printed_again_from_the_project_of_the_slicer(admin: Browser) -> None:
    """Which holds the whole plate, and does not say that only one object was sliced.

    Most prints were written down before anything worked costs out.
    """
    project = new_project(admin)
    hips = "Final revision Hips 2.5mm"
    chest = _sliced(admin, project, "chest.gcode", plate_of(("Chest", 160), (hips, 40)))
    hands = _sliced(admin, project, "hands.gcode", plate_of(("hand", 32), ("hand", 32)))
    plates = _project(("hand", "hand"), ("Chest", hips))
    source = _sliced(admin, project, "gingerbread man.3mf", plates)
    _count(admin, enabled=False)
    _write(admin, project, hands, 7.3, "failed", cause="adhesion")
    _write(admin, project, hands, 64)
    failed = {"failed_pieces": ["FINAL_REVISION_HIPS_2.5MM.STL_ID_1_COPY_0"], "lost": 24}
    assert _write(admin, project, chest, 184, "partial", **failed).status_code == 201
    _count(admin)
    eyes = _sliced(admin, project, "eyes.gcode", plate_of(("eyes", 23)))
    _write(admin, project, eyes, 23)
    assert _made(admin, project) == (0, None)
    assert _missing(admin, project) == [(hips, "chest.gcode", None)]

    # With supports, which weigh something too.
    _write(admin, project, source, 52, plate=2, notes="Only the hips")
    assert (_made(admin, project), _missing(admin, project)) == ((1, None), [])
    costs = [one["cost"] and one["cost"]["total"] for one in reload(admin, project)["prints"]]
    assert costs == [None, None, None, 2.3, 5.2]

    # Nobody could say what it came to. The ones that had a cost keep it.
    admin.send("PUT", "/integrations/cost", {"enabled": True, "settings": {"filament_price": 200}})
    assert admin.send("POST", f"/projects/{project['id']}/prints/costs").status_code == 204
    costs = [one["cost"]["total"] for one in reload(admin, project)["prints"]]
    assert costs == [1.46, 12.8, 36.8, 2.3, 5.2]
    assert _made(admin, project) == (1, 58.56)

    # The same plate, whole this time: nothing else had failed.
    _write(admin, project, source, 210, plate=2)
    _write(admin, project, source, 64, plate=1)
    assert reload(admin, project)["made"]["objects"] == 1
    _write(admin, project, eyes, 23)
    assert reload(admin, project)["made"]["objects"] == 2


@pytest.mark.parametrize(
    ("grams", "objects"), [(50, 1), (None, 1), (190, 2)], ids=["one part", "unknown", "all of it"]
)
def test_what_a_plate_that_is_not_sliced_gave(
    admin: Browser, grams: float | None, objects: int
) -> None:
    """After a part failed, people print it alone, unless the weight says otherwise."""
    project = new_project(admin)
    chest = _sliced(admin, project, "chest.gcode", plate_of(*BODY))
    hips = _sliced(admin, project, "hips.gcode", plate_of(("hips", 50)))
    source = _sliced(admin, project, "man.3mf", _project(tuple(name for name, _grams in BODY)))
    _write(admin, project, chest, 200, "partial", failed_pieces=[HIPS], lost=40)
    # One that failed gives nothing, and neither does one that says no more.
    for result in ("failed", "partial"):
        _write(admin, project, source, 100, result)
        assert _made(admin, project) == (0, None)
    _write(admin, project, source, grams, plate=1)
    assert reload(admin, project)["made"]["objects"] == 1
    # With other hips, the rest of that plate makes a second object, if it was printed.
    _write(admin, project, hips, 50)
    assert reload(admin, project)["made"]["objects"] == objects


def test_a_plate_that_is_not_sliced_and_not_expected(admin: Browser) -> None:
    """Too light to be all of it, and nothing says which part was made."""
    project = new_project(admin)
    _sliced(admin, project, "chest.gcode", plate_of(*BODY))
    source = _sliced(admin, project, "man.3mf", _project(tuple(name for name, _grams in BODY)))
    _write(admin, project, source, 50)
    assert _made(admin, project) == (0, None)
    assert [name for name, _file, _plate in _missing(admin, project)] == [name for name, _ in BODY]
    # What another file made in its place is not missing any more.
    hips = _sliced(admin, project, "hips.gcode", plate_of(("hips", 50)))
    _write(admin, project, hips, 50)
    assert [name for name, _file, _plate in _missing(admin, project)] == ["chest", "legs", "arms"]
    _write(admin, project, source, 170)
    assert reload(admin, project)["made"]["objects"] == 1


def test_a_plate_that_is_not_sliced_and_failed(admin: Browser) -> None:
    """It stopped after a few grams, and what it cost is a part of what the object came to."""
    project = new_project(admin)
    chest = _sliced(admin, project, "chest.gcode", plate_of(*BODY))
    source = _sliced(admin, project, "man.3mf", _project(tuple(name for name, _grams in BODY)))
    _write(admin, project, source, 5, "failed")
    _write(admin, project, chest, 200)
    assert _made(admin, project) == (1, 20.5)


def test_what_failed_on_a_plate_without_names(admin: Browser) -> None:
    """Something of it is missing, and nobody knows what: it is not whole."""
    project = new_project(admin)
    file = _sliced(admin, project, "wheels.gcode", plate_of(("", 10), ("", 10)))
    label = file["versions"][-1]["details"]["plates"][0]["pieces"][0]["label"]
    answer = _write(admin, project, file, 20, "partial", failed_pieces=[label], lost=10)
    assert answer.status_code == 201, answer.text
    assert _made(admin, project) == (0, None)
    _write(admin, project, file, 20)
    assert _made(admin, project) == (1, 4)


def test_a_mesh_that_is_printed(admin: Browser) -> None:
    """Its name says which part it is, and another one is not for the object."""
    project = new_project(admin)
    chest = _sliced(admin, project, "chest.gcode", plate_of(*BODY))
    _write(admin, project, chest, 200, "partial", failed_pieces=[HIPS], lost=40)
    other = add_version(admin, project, "tower.stl", b"solid tower").json()
    _write(admin, project, other, 90)
    assert _made(admin, project) == (0, None)
    hips = add_version(admin, project, "Hips.stl", b"solid hips").json()
    _write(admin, project, hips, 50)
    # 20 for the plate, 5 for the hips, and nothing for the tower.
    assert _made(admin, project) == (1, 25)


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
    assert _missing(admin, project) == [("hips", "chest.gcode", None)]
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
    assert _missing(admin, project) == [(None, "wheel.gcode.3mf", None)]
    # A test whose objects have no name either takes the place of nothing.
    test = _sliced(admin, project, "test.gcode.3mf", _bambu(), quantity=0)
    for _ in range(5):
        _write(admin, project, test, 41.2)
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
    assert _missing(admin, project) == [(None, "box.gcode.3mf", 2)]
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
    # The clips of before are there all the same.
    settings = {"filament_price": 100, "currency": "USD"}
    admin.send("PUT", "/integrations/cost", {"enabled": True, "settings": settings})
    _write(admin, project, clip, 20)
    assert reload(admin, project)["made"] == {
        "objects": 3,
        "each": 2,
        "currency": "USD",
        "missing": [],
    }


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
    # The same plate, for the same printer: people say whether one of them is a try.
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


U1, A1 = "Snapmaker U1", "Bambu Lab A1 mini"


def test_the_same_plate_for_two_printers_counts_once(admin: Browser) -> None:
    """Whichever printer makes it, it is the same object, and only one is needed."""
    project = new_project(admin)
    first = _sliced(admin, project, "body u1.gcode", plate_of(*BODY, printer=U1))
    second = _sliced(admin, project, "body a1.gcode", plate_of(*BODY, printer=A1))
    assert _quantities(admin, project) == {"body a1.gcode": 0, "body u1.gcode": 1}
    # What one costs, and not two.
    assert reload(admin, project)["complete"]["total"] == 20
    _write(admin, project, second, 210)
    assert _made(admin, project) == (1, 21)
    _write(admin, project, first, 200)
    assert _made(admin, project) == (2, 20.5)

    # A third printer, whose plate is too small for all of it.
    _sliced(admin, project, "half.gcode", plate_of(*BODY[:2], printer="Voron 0"))
    assert _quantities(admin, project)["half.gcode"] == 0


def test_the_first_of_two_files_stays_whichever_is_read_first(admin: Browser) -> None:
    """Files that are sent together are read from the last one."""
    project = new_project(admin)
    for name, printer in (("one.gcode", U1), ("two.gcode", A1), ("three.gcode", "Voron 0")):
        _sliced(admin, project, name, plate_of(*BODY, printer=printer))
    with open_database() as db:
        db.execute(update(ProjectFile).values(quantity=1))
        db.execute(update(FileVersion).values(analysis=Analysis.PENDING, details=None))
        db.commit()
        while analysis.read_next(db):
            pass
    assert _quantities(admin, project) == {"one.gcode": 1, "three.gcode": 0, "two.gcode": 0}


def test_two_printers_change_nothing_that_someone_chose(admin: Browser) -> None:
    """A lamp takes four feet, whichever printer makes them."""
    foot = (("foot", 10),)
    project = new_project(admin)
    _sliced(admin, project, "foot u1.gcode", plate_of(*foot, printer=U1), quantity=4)
    _sliced(admin, project, "foot a1.gcode", plate_of(*foot, printer=A1))
    assert _quantities(admin, project) == {"foot a1.gcode": 0, "foot u1.gcode": 4}

    # Someone was faster than the reading: the first one gives way to a number, and not to a zero.
    for chosen, left in ((3, 0), (0, 1)):
        project = new_project(admin)
        _sliced(admin, project, "foot u1.gcode", plate_of(*foot, printer=U1))
        late = _sliced(admin, project, "foot a1.gcode", plate_of(*foot, printer=A1))
        with open_database() as db:
            files = {one.name: one for one in db.scalars(select(ProjectFile))}
            files["foot u1.gcode"].quantity = 1
            files["foot a1.gcode"].quantity = chosen
            version = db.get(FileVersion, files["foot a1.gcode"].versions[0].id)
            assert version is not None
            version.analysis, version.details = Analysis.PENDING, None
            db.commit()
            while analysis.read_next(db):
                pass
        assert late["name"] == "foot a1.gcode"
        assert _quantities(admin, project) == {"foot a1.gcode": chosen, "foot u1.gcode": left}
        admin.send("DELETE", f"/projects/{project['id']}")


@pytest.mark.parametrize(
    ("one", "other"),
    [
        (plate_of(*BODY, printer=U1), plate_of(*BODY, printer="snapmaker  u1")),
        (plate_of(*BODY, printer=U1), plate_of(*BODY, printer="")),
        (plate_of(*BODY, printer=U1), plate_of(*BODY[:3], ("wings", 9), printer=A1)),
        (plate_of(("body", 9), printer=U1), plate_of(("body", 9), printer=A1)),
    ],
    ids=["the same printer", "a printer that is not named", "other objects", "names of nobody"],
)
def test_what_does_not_make_two_files_the_same(admin: Browser, one: bytes, other: bytes) -> None:
    """In doubt, both count, and people say it."""
    project = new_project(admin)
    _sliced(admin, project, "one.gcode", one)
    _sliced(admin, project, "other.gcode", other)
    assert _quantities(admin, project) == {"one.gcode": 1, "other.gcode": 1}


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
