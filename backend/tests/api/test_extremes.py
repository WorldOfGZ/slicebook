"""Numbers that no printer ever gave: a page still shows, and as fast as with the others."""

import time
import uuid
from typing import Any

import pytest
from api.test_consumption import _switch, _use, _write
from conftest import Browser
from library import add_version, new_project, reload
from metadata.test_readers import SLICED, _bambu, _read
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.database import open_database
from slicebook.metadata.values import MOST
from slicebook.models import FileVersion, Print
from slicebook.services import imports, materials
from slicebook.services.materials import Filament

_LONG = "9" * 308


def _filament(grams: float) -> dict[str, Any]:
    return {"type": "PLA", "color": "#ffffff", "grams": grams, "metres": None}


def _plate(number: int, **said: object) -> dict[str, Any]:
    return {
        "number": number,
        "name": "",
        "seconds": None,
        "grams": None,
        "layers": None,
        "filaments": [],
        "objects": [],
        "picture": False,
        "pieces": [],
        **said,
    }


def _said(admin: Browser, project: dict[str, Any], *plates: dict[str, Any]) -> dict[str, Any]:
    """A file with these plates, as an older version of Slicebook kept them."""
    file = add_version(admin, project, f"{uuid.uuid4().hex}.stl").json()
    with open_database() as db:
        _version(db, file).details = {"plates": list(plates)}
        db.commit()
    return file


def _version(db: Session, file: dict[str, Any]) -> FileVersion:
    query = select(FileVersion).where(FileVersion.file_id == uuid.UUID(file["id"]))
    return db.scalars(query).one()


def _of(file: dict[str, Any], **more: object) -> dict[str, Any]:
    return {"version": {"file_id": file["id"], "number": 1}, **more}


def test_a_file_cannot_say_what_no_sum_can_hold(tmp_path: Any) -> None:
    """The rest of what it says is still true."""
    said = SLICED.replace('value="9360"', f'value="{_LONG}"').replace("41.20", _LONG)
    details = _read(tmp_path, ".gcode.3mf", _bambu(**{"Metadata/slice_info.config": said.encode()}))
    plate = details.plates[0]
    assert (plate.seconds, plate.grams, plate.filaments[0].grams) == (None, None, None)
    assert plate.objects == ["arm.stl"]


def test_a_page_opens_whatever_was_kept_of_its_files(admin: Browser) -> None:
    """Before v0.6, the time and the weight of a plate had no limit."""
    _switch(admin, "cost", filament_price=20)
    project = new_project(admin)
    for wrong in (int(_LONG), -5):
        _said(
            admin,
            project,
            _plate(1, seconds=wrong, grams=float(wrong), filaments=[_filament(float(wrong))]),
            _plate(2, seconds=wrong, grams=3.0, filaments=[_filament(float(wrong))] * 2),
        )
    shown = reload(admin, project)
    assert [one["grams"] for one in shown["complete"]["files"]] == [3, 3]
    assert [one["seconds"] for one in shown["complete"]["files"]] == [0, 0]
    assert admin.send("GET", f"/projects/{project['id']}/sheet").status_code == 200


@pytest.mark.parametrize("cost", [True, False])
def test_a_print_that_weighs_nearly_nothing_leaves_the_statistics_alone(
    admin: Browser, cost: bool
) -> None:
    """Shared between three filaments, a hundredth of a gram is nothing once rounded."""
    if cost:
        _switch(admin, "cost", filament_price=20)
    project = new_project(admin)
    three = _said(admin, project, _plate(1, grams=30.0, filaments=[_filament(10.0)] * 3))
    # Eight times ten to the 306: their sum is infinite.
    many = _said(admin, project, _plate(1, grams=20.0, filaments=[_filament(8e306)] * 23))
    least = _said(admin, project, _plate(1, grams=5e-324, filaments=[_filament(1.0)] * 3))
    for file in (three, many, least):
        _write(admin, project, grams=0.01, **_of(file))
    _write(admin, project, grams=10)
    assert _use(admin)["total"]["grams"] == pytest.approx(10.03, abs=0.01)


@pytest.mark.parametrize("known", [(0, 0), (8e307, 8e307, 8e307), (5e-324, 0)])
def test_a_weight_is_shared_whatever_the_parts_are(known: tuple[float, ...]) -> None:
    """Nothing of it is lost, and nothing is made up."""
    parts = materials.share(12, [Filament(grams) for grams in known])
    assert sum(one.grams for one in parts) == pytest.approx(12)
    assert materials.share(12, []) == []


def test_a_file_with_hundreds_of_plates_opens_quickly(admin: Browser) -> None:
    """Each print is not compared with each plate, nor each plate with all the others."""
    _switch(admin, "cost", filament_price=20)
    project = new_project(admin)
    names = [{"name": f"part {at}", "label": str(at), "grams": 1.0} for at in range(900)]
    plates = [_plate(at + 1, seconds=60) for at in range(900)]
    _said(admin, project, *plates)
    named = [_plate(at + 1, seconds=60, pieces=[one]) for at, one in enumerate(names)]
    other = _said(admin, project, *named)
    path = f"/projects/{project['id']}"
    # It is not on the sheet, but some lines may make the same.
    admin.send("PATCH", f"{path}/files/{other['id']}", {"quantity": 0})
    with open_database() as db:
        version = _version(db, other).id
        entry = _write(admin, project, grams=1, **_of(other, plate=1))
        first = db.get_one(Print, uuid.UUID(entry["id"]))
        db.add_all(
            Print(
                project_id=first.project_id,
                version_id=version,
                printed_at=first.printed_at,
                result=first.result,
                plate=at + 1,
                spools=[],
                cost=first.cost,
            )
            for at in range(150)
        )
        db.commit()
    started = time.perf_counter()
    assert admin.send("GET", f"{path}/sheet").status_code == 200
    assert admin.send("GET", path).status_code == 200
    # It took minutes. A slow computer needs a second or two.
    assert time.perf_counter() - started < 20


def test_a_print_is_from_a_time_when_there_were_printers(admin: Browser) -> None:
    """A year that was typed wrong would stretch the statistics of everyone who sees it."""
    project = new_project(admin)
    path = f"/projects/{project['id']}/prints"
    for day in ("0026-12-10", "1800-01-01", "9999-12-31"):
        body = {"result": "success", "printed_at": f"{day}T10:00:00Z"}
        answer = admin.send("POST", path, body)
        assert (answer.status_code, answer.json()["fields"][0]["field"]) == (422, "body.printed_at")


@pytest.mark.parametrize(
    ("said", "kept"),
    [
        ({"grams": float("inf"), "seconds": 10**400}, (None, None, 2026)),
        ({"grams": float("nan"), "seconds": 0}, (None, None, 2026)),
        ({"grams": 0, "seconds": -4, "plate": 10**30}, (None, None, 2026)),
        ({"grams": 12.5, "seconds": 60}, (12.5, 60, 2026)),
        ({"printed_at": "1800-01-01T00:00:00"}, (None, None, 1984)),
        ({"printed_at": "0001-01-01T00:00:00+14:00"}, (None, None, 1984)),
        ({"printed_at": "9999-12-31T23:59:59-10:00"}, (None, None, 2100)),
    ],
)
def test_an_export_cannot_say_more_than_the_api(
    said: dict[str, Any], kept: tuple[float | None, int | None, int]
) -> None:
    """What makes no sense is left out, and not the print nor the project."""
    entry = imports._Print.model_validate(
        {"printed_at": "2026-12-10T10:00:00Z", "result": "success", **said}
    )
    assert (entry.grams, entry.seconds, entry.printed_at.year) == kept
    assert entry.plate is None
    with pytest.raises(ValidationError):
        imports._Print.model_validate({"printed_at": "yesterday", "result": "success"})


def test_the_limit_is_far_above_what_anyone_prints() -> None:
    """A thousand tons, or thirty years."""
    assert MOST == 1e9
