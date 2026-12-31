"""The settings that a filament printed well with."""

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import Browser
from integrations.spoolman import GALAXY, ORANGE, FakeSpoolman, fake_spoolman
from library import add_version, new_project, plate_of, reload

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture(autouse=True)
def spoolman(admin: Browser) -> Iterator[FakeSpoolman]:
    """A pretend server, with two spools."""
    with fake_spoolman() as fake:
        body = {"enabled": True, "settings": {"address": fake.address}}
        assert admin.send("PUT", "/integrations/spoolman", body).status_code == 200
        yield fake


def _file(  # noqa: PLR0913 - what a slicer says
    admin: Browser,
    project: dict[str, Any],
    name: str,
    nozzle: str,
    bed: str = "70",
    *,
    types: str = "PETG",
    printer: str = "Voron 2.4",
) -> dict[str, Any]:
    """A G-code with its temperatures, once it was read."""
    settings = {
        "wall_loops": "3",
        "nozzle_temperature": nozzle,
        "curr_bed_type": "High Temp Plate",
        "hot_plate_temp": bed,
        "filament_type": types,
        "filament_settings_id": ";".join(f'"My {one}"' for one in types.split(";")),
    }
    lines = "\n".join(f"; {key} = {value}" for key, value in settings.items())
    content = plate_of((name, 10), printer=printer).replace(b"; filament_type = PLA", b"")
    if ";" in types:
        # Both of them are on the plate.
        content = content.replace(b"used [g] = 10", b"used [g] = 5, 5")
        content = content.replace(b"used [mm] = 1000", b"used [mm] = 500, 500")
    return _read(admin, project, f"{name}.gcode", content + b"\n" + lines.encode())


def _read(admin: Browser, project: dict[str, Any], name: str, content: bytes) -> dict[str, Any]:
    """A file, once it was read."""
    file = add_version(admin, project, name, content).json()
    for _ in range(400):
        (found,) = (one for one in reload(admin, project)["files"] if one["id"] == file["id"])
        if found["versions"][0]["analysis"] == "done":
            assert found["versions"][0]["details"]["slicing"]["filaments"], found
            return found
        time.sleep(0.05)
    raise AssertionError("never read")


def _print(
    browser: Browser,
    project: dict[str, Any],
    file: dict[str, Any],
    day: int,
    *spools: str,
    result: str = "success",
) -> None:
    body = {
        "result": result,
        "printed_at": f"2026-11-{day:02}T10:00:00Z",
        "version": {"file_id": file["id"], "number": 1},
        "spools": [{"id": one, "grams": 5} for one in spools or (ORANGE,)],
    }
    answer = browser.send("POST", f"/projects/{project['id']}/prints", body)
    assert answer.status_code == 201, answer.text


def _spool(admin: Browser, spool: str = ORANGE) -> dict[str, Any]:
    return next(one for one in admin.send("GET", "/spools").json() if one["id"] == spool)


def _worked(browser: Browser, name: str, material: str = "PETG") -> list[dict[str, Any]]:
    answer = browser.send("GET", f"/prints/settings?name={name}&material={material}")
    assert answer.status_code == 200, answer.text
    return answer.json()


def _heats(found: list[dict[str, Any]]) -> list[tuple[int, int, int]]:
    return [(one["nozzle"], one["bed"], one["prints"]) for one in found]


def test_good_prints_tell_the_settings_of_their_filament(admin: Browser) -> None:
    """Those that were used most come first, and what failed says nothing."""
    name, material = (_spool(admin)[key] for key in ("name", "material"))
    assert _worked(admin, name, material) == []
    project = new_project(admin)
    hot = _file(admin, project, "arm", "245")
    cold = _file(admin, project, "base", "230", "0")
    bad = _file(admin, project, "shade", "200")
    _print(admin, project, cold, 1)
    _print(admin, project, hot, 2)
    _print(admin, project, hot, 3)
    _print(admin, project, bad, 4, result="failed")
    _print(admin, project, bad, 5, result="partial")
    _print(admin, project, bad, 6, GALAXY)
    first, second = _worked(admin, name, material)
    assert first == {
        "printer": "Voron 2.4",
        "nozzle": 245,
        "bed": 70,
        "surface": "smooth",
        "prints": 2,
        "profile": "My PETG",
        "printed_at": "2026-11-03T10:00:00Z",
        "project_id": project["id"],
        "project": "Desk lamp",
    }
    assert (second["nozzle"], second["bed"], second["prints"]) == (230, 0, 1)
    # Not how someone writes it: it is the same material.
    assert _heats(_worked(admin, name, material.lower())) == [(245, 70, 2), (230, 0, 1)]
    assert _worked(admin, name, "ABS") == []


@pytest.mark.parametrize("extension", ["gcode", "3mf", "ufp"])
def test_the_files_of_cura_tell_it_too(admin: Browser, extension: str) -> None:
    """Even a G-code, which has the temperatures in its commands."""
    spool = _spool(admin)
    project = new_project(admin)
    content = (FIXTURES / f"cura-5.14.1.{extension}").read_bytes()
    _print(admin, project, _read(admin, project, f"lid.{extension}", content), 1)
    assert _heats(_worked(admin, spool["name"], spool["material"])) == [(215, 50, 1)]


def test_a_gcode_of_cura_for_two_extruders_says_less_than_its_project(admin: Browser) -> None:
    """It leaves out what nobody changed, and nothing says which nozzle has which temperature."""
    spool = _spool(admin)
    project = new_project(admin)
    for day, extension in enumerate(("gcode", "3mf"), 1):
        content = (FIXTURES / f"cura-5.14.1-two-extruders.{extension}").read_bytes()
        _print(admin, project, _read(admin, project, f"tee.{extension}", content), day)
        found = _heats(_worked(admin, spool["name"], spool["material"]))
        assert found == ([] if extension == "gcode" else [(205, 60, 1)])


def test_each_printer_has_its_own_temperatures(admin: Browser) -> None:
    """The same number is not as hot everywhere."""
    spool = _spool(admin)
    project = new_project(admin)
    for day, printer in enumerate(("Voron 2.4", "Snapmaker U1"), 1):
        _print(admin, project, _file(admin, project, f"on{day}", "245", printer=printer), day)
    found = _worked(admin, spool["name"], spool["material"])
    assert [(one["printer"], one["prints"]) for one in found] == [
        ("Snapmaker U1", 1),
        ("Voron 2.4", 1),
    ]


def test_of_several_filaments_only_one_that_is_sure(admin: Browser) -> None:
    """A support material does not lend its temperature to the object."""
    spool = _spool(admin)
    other = "PVA" if spool["material"] != "PVA" else "PLA"
    project = new_project(admin)
    pair = f"{spool['material']};{other}"
    both = _file(admin, project, "both", "245,215", "70,55", types=pair)
    _print(admin, project, both, 1)
    assert _heats(_worked(admin, spool["name"], spool["material"])) == [(245, 70, 1)]
    twice = f"{spool['material']};{spool['material']}"
    same = _file(admin, project, "same", "250,215", "70,55", types=twice)
    _print(admin, project, same, 2)
    assert _heats(_worked(admin, spool["name"], spool["material"])) == [(245, 70, 1)]


def test_a_file_that_does_not_say_is_left_out(admin: Browser) -> None:
    """As one that is gone."""
    spool = _spool(admin)
    project = new_project(admin)
    silent = add_version(admin, project).json()
    _print(admin, project, silent, 1)
    hot = _file(admin, project, "arm", "245")
    _print(admin, project, hot, 2)
    assert len(_worked(admin, spool["name"], spool["material"])) == 1
    admin.send("DELETE", f"/projects/{project['id']}/files/{hot['id']}")
    assert _worked(admin, spool["name"], spool["material"]) == []


def test_only_the_prints_that_one_can_see(admin: Browser, invite: Callable[..., Browser]) -> None:
    """The name of a profile and of a project are those of their people."""
    spool = _spool(admin)
    project = new_project(admin)
    _print(admin, project, _file(admin, project, "arm", "245"), 1)
    guest = invite("guest")
    assert _worked(guest, spool["name"], spool["material"]) == []
    member = {"username": "guest", "role": "viewer"}
    admin.send("PUT", f"/projects/{project['id']}/members", member)
    assert len(_worked(guest, spool["name"], spool["material"])) == 1
    settings = admin.send("GET", "/settings").json()["settings"]
    admin.send("PUT", "/settings", {**settings, "print_journal": False})
    assert _worked(admin, spool["name"], spool["material"]) == []
