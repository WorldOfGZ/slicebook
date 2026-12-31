"""The filaments of a project that is not sliced. test_readers.py describes the real files."""

import io
import json
import zipfile
from collections.abc import Mapping
from pathlib import Path

import pytest
from library import archive

from slicebook.metadata import painting, planned
from slicebook.metadata.__main__ import main
from slicebook.metadata.details import Details

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SLICED = "Metadata/slice_info.config"
MODEL = "3D/3dmodel.model"

type Known = list[tuple[str | None, str | None]]


def _known(details: Details) -> list[Known]:
    return [[(one.type, one.color) for one in plate.filaments] for plate in details.plates]


@pytest.mark.parametrize(
    "name", ["bambu-studio-2.9.2.gcode.3mf", "orcaslicer-2.5.4-changed.gcode.3mf"]
)
def test_what_is_planned_is_what_the_slicer_uses(tmp_path: Path, name: str) -> None:
    """The same project, with and without what its slicer wrote once it was sliced."""
    whole = Details.model_validate_json(main(FIXTURES / name, ".gcode.3mf", tmp_path))
    before = io.BytesIO()
    with zipfile.ZipFile(FIXTURES / name) as project, zipfile.ZipFile(before, "w") as other:
        for one in project.namelist():
            if one != SLICED:
                other.writestr(one, project.read(one))
    (tmp_path / "before").write_bytes(before.getvalue())
    plan = Details.model_validate_json(main(tmp_path / "before", ".3mf", tmp_path))
    assert _known(plan) == _known(whole)
    assert len(_known(plan)[0]) == 2
    # Slicing tells how much of each.
    assert [one.grams for one in plan.plates[0].filaments] == [None, None]
    assert all(one.grams for one in whole.plates[0].filaments)


def test_each_plate_of_a_real_project_has_its_own(tmp_path: Path) -> None:
    """Eight filaments in the project, and two at most on a plate."""
    path = FIXTURES / "snapmaker-orca-2.4.2.3mf"
    details = Details.model_validate_json(main(path, ".3mf", tmp_path))
    colors = [[color for _, color in plate] for plate in _known(details)]
    assert colors == [
        ["#d9dfe5", "#f97429"],
        ["#e72f1d"],
        ["#003776"],
        ["#080a0d"],
    ]


def _part(extruder: int | None = None, kind: str = "normal_part", number: int = 1) -> str:
    own = f'<metadata key="extruder" value="{extruder}"/>' if extruder else ""
    return f'<part id="{number}" subtype="{kind}">{own}</part>'


def _object(number: int, parts: str = "", **own: object) -> str:
    written = "".join(f'<metadata key="{key}" value="{value}"/>' for key, value in own.items())
    return f'<object id="{number}">{written}{parts}</object>'


def _plate(*objects: int) -> str:
    standing = "".join(
        f'<model_instance><metadata key="object_id" value="{one}"/></model_instance>'
        for one in objects
    )
    return f"<plate>{standing}</plate>"


def _used(
    tmp_path: Path,
    content: str,
    settings: Mapping[str, object] | None = None,
    files: Mapping[str, str] | None = None,
) -> list[str]:
    """The filaments of each plate, by their letter."""
    names = "abcdefgh"
    project = {
        "filament_type": ["PLA"] * 4 + ["PETG"] * 4,
        "filament_colour": [f"#{letter * 6}" for letter in "abcdef01"],
        **(settings or {}),
    }
    parts = {
        MODEL: "<model><resources/></model>",
        "Metadata/project_settings.config": json.dumps(project),
        "Metadata/model_settings.config": f"<config>{content}</config>",
        **(files or {}),
    }
    (tmp_path / "sent").write_bytes(archive(**{name: one.encode() for name, one in parts.items()}))
    details = Details.model_validate_json(main(tmp_path / "sent", ".3mf", tmp_path))
    letters = dict(zip((f"#{letter * 6}" for letter in "abcdef01"), names, strict=True))
    return ["".join(letters[color or ""] for _, color in plate) for plate in _known(details)]


def test_a_part_has_its_own_or_the_one_of_its_object(tmp_path: Path) -> None:
    """What is not printed, such as a hole, has none."""
    parts = _part(3) + _part() + _part(5, "negative_part") + _part(6, "support_blocker")
    content = _object(1, parts, extruder=2) + _object(2) + _object(3, extruder=8)
    assert _used(tmp_path, content + _plate(1) + _plate(2, 3) + _plate()) == ["bc", "ah", ""]
    # A part that changes the settings of a place prints there.
    content = _object(1, _part(1) + _part(4, "modifier_part"), extruder=1)
    assert _used(tmp_path, content + _plate(1)) == ["ad"]
    # Its filament was taken out of the project.
    assert _used(tmp_path, _object(1, extruder=9) + _plate(1)) == [""]


def test_supports_and_places_may_have_their_own(tmp_path: Path) -> None:
    """For the whole project, or for one object. Supports only count when there are some."""
    content = (
        _object(1, extruder=1) + _object(2, extruder=1, enable_support=1) + _plate(1) + _plate(2)
    )
    own = {"support_filament": "3", "support_interface_filament": "4"}
    assert _used(tmp_path, content, own) == ["a", "acd"]
    assert _used(tmp_path, content, own | {"raft_layers": "2"}) == ["acd", "acd"]
    # 0 is the one of the object.
    places = {"sparse_infill_filament_id": "2", "outer_wall_filament_id": "0"}
    assert _used(tmp_path, content, places) == ["ab", "ab"]
    content = _object(1, extruder=1, top_surface_filament_id=6) + _plate(1)
    assert _used(tmp_path, content) == ["af"]


def test_a_height_can_call_for_another(tmp_path: Path) -> None:
    """As for a sign whose letters are printed last. A pause changes nothing."""
    heights = """<custom_gcodes_per_layer>
      <plate><plate_info id="1"/><layer top_z="1" type="1" extruder="4"/></plate>
      <plate><plate_info id="2"/><layer top_z="1.2" type="2" extruder="3"/></plate>
    </custom_gcodes_per_layer>"""
    content = _object(1, extruder=1) + _plate(1) + _plate(1)
    assert _used(tmp_path, content, files={planned.HEIGHTS: heights}) == ["a", "ac"]


def _mesh(number: int, *painted: str) -> str:
    triangles = "".join(f'<triangle v1="0" v2="1" v3="2" paint_color="{one}"/>' for one in painted)
    return f'<object id="{number}" type="model"><mesh>{triangles}</mesh></object>'


def test_painted_filaments_count_for_the_object_they_are_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whether its shape is in the model itself, or in a file of its own."""
    # Cut in three, a piece in the base colour, one in the third filament, one in the second.
    cut = "80C02"
    model = f"""<model><resources>
      {_mesh(1, "4")}
      {_mesh(2)}
      <object id="7"><components>
        <component p:path="/3D/Objects/arm.model" objectid="1" transform="1 0 0"/>
      </components></object>
      <object id="8"><components><component objectid="2"/></components></object>
    </resources></model>"""
    files = {
        MODEL: model,
        "3D/Objects/arm.model": f"<model>{_mesh(1, cut)}{_mesh(9, '2FC')}</model>",
    }
    content = "".join(_object(one, extruder=5) for one in (1, 7, 8))
    plates = _plate(1) + _plate(7) + _plate(8)
    assert _used(tmp_path, content + plates, files=files) == ["ae", "bce", "e"]
    # Files are read in pieces: nothing is lost between two of them.
    for size in (1, 7, 64):
        monkeypatch.setattr(painting, "_CHUNK", size)
        with zipfile.ZipFile(tmp_path / "sent") as project:
            found = painting.read(project, MODEL)
        painted = {number: one.filaments for number, one in found.items()}
        assert painted == {"1": {1}, "7": {0, 2, 3}, "8": set()}


def test_a_painted_number_can_be_long() -> None:
    """Past the seventeenth filament, it takes one digit more. A text cut short gives nothing."""
    assert list(painting._leaves(b"4")) == [1]
    assert list(painting._leaves(b"0C")) == [3]
    assert list(painting._leaves(b"ACBC")) == [14, 13]
    assert list(painting._leaves(b"2FC")) == [20]
    assert list(painting._leaves(b"")) == []


def test_a_project_without_colours_says_nothing(tmp_path: Path) -> None:
    """Nothing is made up, and a single filament needs no look at the shapes."""
    content = _object(1, extruder=1) + _plate(1)
    assert _used(tmp_path, content, {"filament_colour": []}) == [""]
    assert _used(tmp_path, content, {"filament_colour": ["#aaaaaa"]}) == ["a"]
