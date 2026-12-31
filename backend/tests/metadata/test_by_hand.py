"""What someone did on the objects of a project. The files named "by-hand" are real.

A T whose wings hang in the air, and a lid. One wing asks for supports, the other one refuses them.
The seam and the fuzzy skin are painted too, the layers of the T are not all as high, the lid is
denser between two heights, and the print stops once. Each slicer read all of it, sliced it from the
command line, and wrote it again. The movements were taken out of the G-code of PrusaSlicer.
"""

import json
import zipfile
from pathlib import Path

import pytest
from library import archive

from slicebook.metadata import by_hand, compare, painting
from slicebook.metadata.__main__ import main
from slicebook.metadata.details import (
    ByHand,
    Comparison,
    Details,
    HandKind,
    Slicing,
    Stop,
    StopKind,
    Supports,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
REAL = ("orcaslicer-2.5.4-by-hand.gcode.3mf", "bambu-studio-2.9.2-by-hand.gcode.3mf")
MODEL = "3D/3dmodel.model"


def _details(path: Path, extension: str, folder: Path) -> Details:
    return Details.model_validate_json(main(path, extension, folder))


def _slicing(details: Details) -> Slicing:
    assert details.slicing
    return details.slicing


def _hand(details: Details) -> ByHand:
    found = _slicing(details).by_hand
    assert found
    return found


@pytest.mark.parametrize("name", REAL)
def test_what_real_slicers_write_is_found(tmp_path: Path, name: str) -> None:
    """All of it, on the right object. OrcaSlicer does not write them in the order of the model."""
    details = _details(FIXTURES / name, ".gcode.3mf", tmp_path)
    hand = _hand(details)
    assert [(one.kind, one.names) for one in hand.painted] == [
        (HandKind.SUPPORTS, ["tee.stl"]),
        (HandKind.SUPPORTS_BLOCKED, ["tee.stl"]),
        (HandKind.SEAM, ["tee.stl"]),
        (HandKind.FUZZY_SKIN, ["tee.stl"]),
    ]
    assert hand.varied
    assert (hand.varied.names, hand.varied.lowest, hand.varied.highest) == (["tee.stl"], 0.12, 0.24)
    (own,) = _slicing(details).objects
    assert (own.names, own.bottom, own.top) == (["lid.stl"], 0.4, 1.4)
    assert own.settings == {"layer_height": "0.1", "sparse_infill_density": "40%"}
    (plate,) = details.plates
    assert plate.supports is True
    assert plate.stops == [
        Stop(kind=StopKind.PAUSE, height=2, message="Put the magnet in"),
        Stop(kind=StopKind.FILAMENT, height=4),
    ]


@pytest.mark.parametrize("name", REAL)
def test_the_gcode_alone_says_what_it_can(tmp_path: Path, name: str) -> None:
    """Whether there are supports, and where it pauses. Nothing of what was painted."""
    path = tmp_path / "plate.gcode"
    with zipfile.ZipFile(FIXTURES / name) as project:
        path.write_bytes(project.read("Metadata/plate_1.gcode"))
    details = _details(path, ".gcode", tmp_path)
    assert _slicing(details).by_hand is None
    (plate,) = details.plates
    assert plate.supports is True
    assert plate.stops == [Stop(kind=StopKind.PAUSE, height=2)]


def test_the_gcode_of_prusaslicer(tmp_path: Path) -> None:
    """It shows a message on the printer, and changes the colour by hand."""
    path = FIXTURES / "prusaslicer-2.7.2-by-hand.gcode"
    details = _details(path, ".gcode", tmp_path)
    found = _slicing(details)
    assert (found.supports, found.supports_manual) == (Supports.NORMAL, True)
    assert (found.support_gap, found.support_interface) == (0.2, 3)
    # One setting for both: the outside loses what the holes gain.
    assert (found.outside, found.holes) == (-0.05, 0.05)
    assert (found.generator, found.sequence, found.scarf) == ("arachne", "layer", False)
    (plate,) = details.plates
    assert plate.supports is True
    # The heights that it really prints at.
    assert plate.stops == [
        Stop(kind=StopKind.PAUSE, height=2.08, message="Put the magnet in"),
        Stop(kind=StopKind.COLOR, height=4.21),
    ]


def test_files_without_anything_done_by_hand(tmp_path: Path) -> None:
    """Nothing is a sure answer, when the slicer would have said it."""
    for name in ("orcaslicer-2.5.4.gcode.3mf", "bambu-studio-2.9.2.gcode.3mf"):
        details = _details(FIXTURES / name, ".gcode.3mf", tmp_path)
        assert _hand(details) == ByHand()
        assert [(one.supports, one.stops) for one in details.plates] == [(False, [])]
    project = _details(FIXTURES / "snapmaker-orca-2.4.2.3mf", ".3mf", tmp_path)
    assert {(one.supports, len(one.stops or [])) for one in project.plates} == {(None, 0)}
    # Its movements are packed, and nobody looks at them.
    packed = _details(FIXTURES / "prusaslicer-2.7.2.bgcode", ".bgcode", tmp_path)
    assert [(one.supports, one.stops) for one in packed.plates] == [(None, None)]


def _triangle(paint: str = "", corners: str = 'v1="0" v2="1" v3="2"') -> str:
    return f"<triangle {corners} {paint}/>"


def _object(number: int, *triangles: str) -> str:
    return f'<object id="{number}" type="model"><mesh>{"".join(triangles)}</mesh></object>'


def _item(number: int, name: str, inside: str = "", **own: str) -> str:
    written = "".join(f'<metadata key="{key}" value="{value}"/>' for key, value in own.items())
    return f'<object id="{number}"><metadata key="name" value="{name}"/>{written}{inside}</object>'


def _project(
    path: Path, model: str, parts: str, files: dict[str, str] | None = None, **chosen: str
) -> Path:
    settings = {"wall_loops": "2", "layer_height": "0.2", "enable_support": "1", **chosen}
    whole = {
        MODEL: f"<model><resources>{model}</resources></model>",
        "Metadata/project_settings.config": json.dumps(settings),
        "Metadata/model_settings.config": f"<config>{parts}</config>",
        **(files or {}),
    }
    path.write_bytes(archive(**{name: content.encode() for name, content in whole.items()}))
    return path


def _found(path: Path) -> dict[HandKind, list[str]]:
    hand = _hand(_details(path, ".3mf", path.parent))
    return {one.kind: one.names for one in hand.painted}


def test_supports_that_are_turned_off_are_ignored(tmp_path: Path) -> None:
    """Tried with both slicers: painted or not, they print none. Unless one object has its own."""
    painted = _triangle('paint_supports="4"')
    model = _object(1, painted) + _object(2, painted, _triangle('paint_supports="8"'))
    parts = _item(1, "arm") + _item(2, "lid", enable_support="1")
    path = tmp_path / "project.3mf"
    assert _found(_project(path, model, parts, enable_support="0")) == {
        HandKind.SUPPORTS: ["lid"],
        HandKind.SUPPORTS_IGNORED: ["arm"],
        HandKind.SUPPORTS_BLOCKED: ["lid"],
    }
    # The first layers can be held, whatever the rest.
    first = _project(path, model, parts, enable_support="0", enforce_support_layers="2")
    assert HandKind.SUPPORTS_IGNORED not in _found(first)


def test_a_part_can_ask_for_supports_or_refuse_them(tmp_path: Path) -> None:
    """A cube that is not printed, placed where they matter."""

    def part(kind: str, at: int) -> str:
        return (
            f'<part id="9" subtype="{kind}"><metadata key="name" value="Cube"/>'
            f'<metadata key="matrix" value="1 0 0 {at}"/></part>'
        )

    def marks(at: int) -> dict[HandKind, str]:
        inside = part("support_enforcer", at) + part("support_blocker", 3) + part("normal_part", 1)
        path = _project(tmp_path / "project.3mf", _object(1), _item(1, "arm", inside))
        assert _found(path) == {
            HandKind.SUPPORTS: ["arm"],
            HandKind.SUPPORTS_BLOCKED: ["arm"],
        }
        hand = _hand(_details(path, ".3mf", tmp_path))
        return {one.kind: one.mark for one in hand.painted}

    # One of them was moved.
    before, after = marks(1), marks(2)
    assert before[HandKind.SUPPORTS] != after[HandKind.SUPPORTS]
    assert before[HandKind.SUPPORTS_BLOCKED] == after[HandKind.SUPPORTS_BLOCKED]


def test_painting_in_another_way_shows(tmp_path: Path) -> None:
    """More of it, or elsewhere. Saving the same again changes nothing."""

    def mark(*triangles: str) -> str:
        path = _project(tmp_path / "project.3mf", _object(1, *triangles), _item(1, "arm"))
        (one,) = _hand(_details(path, ".3mf", tmp_path)).painted
        return one.mark

    other = 'v1="3" v2="4" v3="5"'
    painted = _triangle('paint_supports="4"')
    first = mark(painted, _triangle("", other))
    assert mark(painted, _triangle("", other)) == first
    assert mark(painted, _triangle('paint_supports="4"', other)) != first
    assert mark(_triangle(), _triangle('paint_supports="4"', other)) != first
    # Something else is painted on the same triangle.
    both = _project(
        tmp_path / "both.3mf",
        _object(1, _triangle('paint_seam="4" paint_supports="4"')),
        _item(1, "arm"),
    )
    marks = {one.kind: one.mark for one in _hand(_details(both, ".3mf", tmp_path)).painted}
    assert marks[HandKind.SUPPORTS] == first


def test_fuzzy_skin_can_be_turned_off_for_good(tmp_path: Path) -> None:
    """OrcaSlicer has a word for it, and another one for "only where it is painted"."""
    model, parts = _object(1, _triangle('paint_fuzzy_skin="4"')), _item(1, "arm")
    path = tmp_path / "project.3mf"
    assert _found(_project(path, model, parts, fuzzy_skin="none")) == {HandKind.FUZZY_SKIN: ["arm"]}
    assert _found(_project(path, model, parts, fuzzy_skin="disabled_fuzzy")) == {}


def test_an_object_made_of_several_shapes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each in a file of its own, which is read in pieces: nothing is lost between two of them."""
    model = """<object id="7"><components>
      <component p:path="/3D/Objects/arm.model" objectid="1"/><component objectid="2"/>
    </components></object>"""
    shapes = _object(1, _triangle(), _triangle('paint_supports="4"')) + _object(5, _triangle())
    content = archive(
        **{
            MODEL: f"<model>{_object(2, _triangle('paint_seam="8"'))}{model}</model>".encode(),
            "3D/Objects/arm.model": f"<model>{shapes}</model>".encode(),
        }
    )
    path = tmp_path / "project.3mf"
    path.write_bytes(content)
    seen: list[dict[str, painting.Paint]] = []
    for size in (1, 7, 64, 1024 * 1024):
        monkeypatch.setattr(painting, "_CHUNK", size)
        with zipfile.ZipFile(path) as project:
            seen.append(painting.read(project, MODEL))
    assert all(one == seen[0] for one in seen)
    assert set(seen[0]["7"].marks) == {("supports", 1), ("seam", 2)}
    assert set(seen[0]["2"].marks) == {("seam", 2)}


def test_a_tag_without_an_end_is_given_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without it, each piece of the file would be read with all those before it."""
    monkeypatch.setattr(painting, "_CHUNK", 16)
    monkeypatch.setattr(painting, "_ENDLESS", 64)
    endless = '<triangle paint_seam="' + "0" * 1000 + '4"/>'
    model = _object(1, _triangle('paint_supports="4"'), endless, _triangle('paint_supports="8"'))
    path = tmp_path / "project.3mf"
    path.write_bytes(archive(**{MODEL: model.encode()}))
    with zipfile.ZipFile(path) as project:
        found = painting.read(project, MODEL)
    assert set(found["1"].marks) == {("supports", 1), ("supports", 2)}


def test_the_words_of_prusaslicer(tmp_path: Path) -> None:
    """Other names for the same things, all in one model."""
    paint = 'slic3rpe:custom_supports="4" slic3rpe:custom_seam="8" slic3rpe:fuzzy_skin="4"'
    volumes = (
        '<volume firstid="0" lastid="1"><metadata type="volume" key="volume_type"'
        ' value="ModelPart"/></volume><volume firstid="2" lastid="3"><metadata type="volume"'
        ' key="volume_type" value="SupportBlocker"/></volume>'
    )
    lines = "; perimeters = 2\n; layer_height = 0.2\n; support_material = 1\n"
    files = {
        MODEL: f"<model>{_object(1, _triangle(paint))}</model>",
        "Metadata/Slic3r_PE.config": lines,
        "Metadata/Slic3r_PE_model.config": f"<config>{_item(1, 'arm', volumes)}</config>",
        "Metadata/Slic3r_PE_layer_heights_profile.txt": "object_id=1|0;0.2;0.2;0.2;4;0.1;9;0.3\n",
        "Metadata/Prusa_Slicer_layer_config_ranges.xml": '<objects><object id="1"><range min_z="1"'
        ' max_z="2.5"><option opt_key="perimeters">5</option></range></object></objects>',
        "Metadata/thumbnail.png": "",
        "Metadata/Prusa_Slicer_custom_gcode_per_print_z.xml": "".join(
            f'<?xml version="1.0" encoding="utf-8"?>\n<custom_gcodes_per_print_z bed_idx="{bed}">'
            f'<code print_z="{height}" type="0" extruder="1" color="#E0C040" extra=""/>'
            "</custom_gcodes_per_print_z>\n"
            for bed, height in ((0, 3), (1, 5))
        ),
    }
    path = tmp_path / "project.3mf"
    path.write_bytes(archive(**{name: content.encode() for name, content in files.items()}))
    details = _details(path, ".3mf", tmp_path)
    assert _found(path) == {
        HandKind.SUPPORTS: ["arm"],
        HandKind.SUPPORTS_BLOCKED: ["arm"],
        HandKind.SEAM: ["arm"],
        HandKind.FUZZY_SKIN: ["arm"],
    }
    varied = _hand(details).varied
    assert varied
    assert (varied.lowest, varied.highest) == (0.1, 0.3)
    (own,) = _slicing(details).objects
    assert (own.bottom, own.top, own.settings) == (1, 2.5, {"perimeters": "5"})
    # Its first bed, the only one that has a picture here.
    assert [one.stops for one in details.plates] == [[Stop(kind=StopKind.COLOR, height=3)]]


@pytest.mark.parametrize(
    "line",
    [
        # As high everywhere, but for the first layer.
        "object_id=1|0;0.28;0.28;0.28;0.28;0.2;12;0.2",
        "object_id=1|0;0.2",
        "object_id=4|0;0.2;0.2;0.2;4;0.1;9;0.3",
        "object_id=0|0;0.2;0.2;0.2;4;0.1;9;0.3",
        "object_id=x|0;0.2;0.2;0.2;4;0.1;9;0.3",
        "0;0.2;0.2;0.2;4;0.1;9;0.3",
        "",
    ],
)
def test_layers_that_are_as_high_everywhere(tmp_path: Path, line: str) -> None:
    """Nothing is said of what does not change, nor of an object that is not there."""
    files = {"Metadata/layer_heights_profile.txt": line}
    path = _project(tmp_path / "project.3mf", _object(1), _item(1, "arm"), files)
    assert _hand(_details(path, ".3mf", tmp_path)).varied is None


def _ranges(infill: str, height: str = "0.2") -> dict[str, str]:
    options = {"extruder": "0", "layer_height": height, "sparse_infill_density": infill}
    written = "".join(f'<option opt_key="{key}">{one}</option>' for key, one in options.items())
    inside = f'<object id="1"><range min_z="0.4" max_z="12.50000001">{written}</range></object>'
    stranger = '<object id="8"><range min_z="1" max_z="2"/></object>'
    return {"Metadata/layer_config_ranges.xml": f"<objects>{inside}{stranger}</objects>"}


def test_a_part_of_the_height_has_its_own_settings(tmp_path: Path) -> None:
    """Told apart from those of the whole object, and compared between two versions."""

    def project(name: str, files: dict[str, str]) -> Path:
        parts = _item(1, "arm", wall_loops="4")
        chosen = {"sparse_infill_density": "15%"}
        return _project(tmp_path / f"{name}.3mf", _object(1), parts, files, **chosen)

    now, before = project("now", _ranges("80%")), project("before", _ranges("40%"))
    own = _slicing(_details(now, ".3mf", tmp_path)).objects
    assert [(one.names, one.bottom, one.top, one.settings) for one in own] == [
        (["arm"], None, None, {"wall_loops": "4"}),
        # Its layers are as high as elsewhere.
        (["arm"], 0.4, 12.5, {"sparse_infill_density": "80%"}),
    ]

    def changes(older: Path) -> list[tuple[object, ...]]:
        found = Comparison.model_validate_json(compare.main(now, ".3mf", older, ".3mf"))
        return [
            (one.object, one.bottom, one.top, one.name, one.before, one.after)
            for one in found.changes
        ]

    said = ("arm", 0.4, 12.5, "sparse_infill_density")
    assert changes(before) == [(*said, "40%", "80%")]
    # Without any, it had the setting of the others.
    assert changes(project("none", {})) == [(*said, "15%", "80%")]
    assert changes(now) == []


def test_what_stops_a_print_is_in_order(tmp_path: Path) -> None:
    """From the lowest, by plate, and only what has a meaning."""

    def layer(height: str, kind: str, extra: str = "") -> str:
        return f'<layer top_z="{height}" type="{kind}" extra="{extra}"/>'

    many = "".join(layer(str(at), "2") for at in range(100))
    content = (
        f'<custom_gcodes_per_layer><plate><plate_info id="1"/>{layer("9", "4", "M300")}'
        f"{layer('2.4', '1')}{layer('high', '1')}{layer('3', '9')}{layer('5', '3')}</plate>"
        f'<plate><plate_info id="2"/>{many}</plate></custom_gcodes_per_layer>'
    )
    found = by_hand.stops(content.encode())
    assert found[1] == [
        Stop(kind=StopKind.PAUSE, height=2.4),
        Stop(kind=StopKind.GCODE, height=5),
        # What it does is for the printer, and not for people.
        Stop(kind=StopKind.GCODE, height=9),
    ]
    assert [one.height for one in found[2]] == list(range(by_hand.MOST_STOPS))
    files = {by_hand.STOPS[0]: content}
    plates = '<plate><metadata key="plater_id" value="1"/></plate>'
    path = _project(tmp_path / "project.3mf", _object(1), _item(1, "arm") + plates, files)
    (plate,) = _details(path, ".3mf", tmp_path).plates
    assert len(plate.stops or []) == 3


def test_only_so_many_are_named(tmp_path: Path) -> None:
    """A plate can hold hundreds of the same."""
    painted = _triangle('paint_supports="4"')
    model = "".join(_object(at, painted) for at in range(1, 101))
    parts = "".join(_item(at, f"clip {at}") for at in range(1, 101))
    ranges = "".join('<range min_z="1" max_z="2"/>' for _ in range(300))
    files = {
        by_hand.RANGES[0]: f'<objects><object id="1">{ranges}</object></objects>',
        by_hand.PROFILES[0]: "\n".join(
            f"object_id={at}|0;0.2;0.2;0.2;4;0.1;9;0.3" for at in range(1, 101)
        ),
    }
    path = _project(tmp_path / "project.3mf", model, parts, files)
    hand = _hand(_details(path, ".3mf", tmp_path))
    assert hand.varied
    assert [len(names) for names in (hand.painted[0].names, hand.varied.names)] == [30, 30]
    assert len(by_hand.ranges(files[by_hand.RANGES[0]].encode(), {})) == 200
