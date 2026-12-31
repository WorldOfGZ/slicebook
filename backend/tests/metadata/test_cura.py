"""The three files of Cura: a G-code, a project and a ".ufp".

Those of ``fixtures`` are real. Cura 5.14.1 made them in a container, for printers that are only
described to it: a Creality CR-10 with a profile that "Jane Doe" would have saved, an Ultimaker S5
whose second extruder prints the supports, and an Ender-3 with a raft. Most of their movements were
taken out, nothing else.
"""

import io
import json
import zipfile
from pathlib import Path

import pytest
from library import archive
from metadata.test_readers import FIXTURES, _read
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from slicebook.metadata import compare, cura, cura_painting, cura_project, threemf, ufp
from slicebook.metadata.__main__ import main
from slicebook.metadata.cura_layers import Layers
from slicebook.metadata.details import (
    Comparison,
    Details,
    HandKind,
    Loaded,
    Personal,
    Slicing,
    Stop,
    StopKind,
    Supports,
)
from slicebook.metadata.painting import HELD, REFUSED, WANTED, Paint
from slicebook.metadata.settings import Settings

ONE, TWO = "cura-5.14.1", "cura-5.14.1-two-extruders"
KINDS = (".gcode", ".3mf", ".ufp")
PAUSE = Stop(kind=StopKind.PAUSE, height=4.2, message="Put the nut in")


def _details(name: str, extension: str, folder: Path) -> Details:
    return Details.model_validate_json(main(FIXTURES / f"{name}{extension}", extension, folder))


def _slicing(details: Details) -> Slicing:
    assert details.slicing
    return details.slicing


def _with(name: str, *changes: tuple[str, str, str], without: str = "nothing") -> bytes:
    """A real archive with some of its texts replaced: the end of a name, what goes, what comes."""
    written = io.BytesIO()
    with zipfile.ZipFile(FIXTURES / name) as old, zipfile.ZipFile(written, "w") as new:
        for entry in old.namelist():
            content = old.read(entry)
            for end, before, after in changes:
                if entry.endswith(end):
                    assert before.encode() in content, (entry, before)
                    content = content.replace(before.encode(), after.encode())
            if not entry.endswith(without):
                new.writestr(entry, content)
    return written.getvalue()


def _gcode(*lines: str, whole: str = "", each: tuple[str, ...] = (), name: str = "Mine") -> bytes:
    """A G-code of Cura, with the settings that were changed as it writes them."""
    said = ""
    if whole or each:
        about = f"[general]\nversion = 4\nname = {name}\ndefinition = creality_cr10\n\n[values]\n"
        told = {"global_quality": about + whole, "extruder_quality": [about + one for one in each]}
        escaped = json.dumps(told).replace("\\", "\\\\")
        said = "".join(f";SETTING_3 {escaped[at : at + 69]}\n" for at in range(0, len(escaped), 69))
    head = ";FLAVOR:Marlin\n;TIME:600\n;Filament used: 1m\n;Layer height: 0.2\n"
    body = "\n".join(lines)
    return f"{head};Generated with Cura_SteamEngine 5.14.1\n{body}\n{said}".encode()


@pytest.mark.parametrize("extension", KINDS)
def test_the_same_print_in_three_files(tmp_path: Path, extension: str) -> None:
    """Each says what it knows, in the words of the other slicers."""
    details = _details(ONE, extension, tmp_path)
    assert (details.slicer, details.printer) == ("Cura 5.14.1", "Creality CR-10")
    assert details.layer_height == 0.16
    (plate,) = details.plates
    assert sorted(plate.objects) == ["lid.stl", "tee.stl"]
    assert plate.stops == [PAUSE]
    assert plate.picture == (extension != ".gcode")
    found = _slicing(details)
    assert (found.profile, found.walls, found.infill, found.pattern) == (
        "Jane Doe strong",
        4,
        35,
        "gyroid",
    )
    assert (found.supports, found.brim_width, found.holes) == (Supports.TREE, 6, 0.1)
    assert found.extras == ["ironing"]
    assert found.changed == [
        *("brim", "infill", "ironing", "layer_height", "nozzle", "sizes", "supports", "walls")
    ]
    assert found.others == {"retraction_amount": "4.5"}
    assert Personal.PROFILES in details.personal


def test_a_gcode_only_tells_what_was_changed(tmp_path: Path) -> None:
    """The rest is said to be unknown, and never guessed."""
    details = _details(ONE, ".gcode", tmp_path)
    found = _slicing(details)
    assert found.partial
    assert (found.based_on, found.seam, found.first_layer, found.top_layers) == (None,) * 4
    assert (found.raft, found.sequence, found.outer_wall_speed) == (0, None, None)
    # There is a brim, and nothing says on which side.
    assert found.brim == "on"
    # From the movements.
    assert found.filaments == [Loaded(nozzle=215, bed=50)]
    (plate,) = details.plates
    assert (plate.seconds, plate.layers, plate.grams, plate.supports) == (3124, 87, None, True)
    assert details.personal == [Personal.PROFILES]


def test_a_project_tells_everything_but_its_time(tmp_path: Path) -> None:
    """What nobody changed, what an object has for itself, and where supports are kept away."""
    details = _details(ONE, ".3mf", tmp_path)
    found = _slicing(details)
    assert not found.partial
    assert details.nozzle == 0.4
    assert (found.based_on, found.seam, found.first_layer) == ("Standard Quality", "back", 0.2)
    assert (found.top_layers, found.bottom_layers, found.sequence) == (5, 5, "layer")
    assert (found.supports_angle, found.support_gap, found.brim, found.raft) == (
        51,
        0.16,
        "outer",
        0,
    )
    assert (found.outer_wall_speed, found.infill_speed) == (25, 50)
    assert found.filaments == [Loaded(type="PLA", profile="Generic PLA", nozzle=215, bed=50)]
    (lid,) = found.objects
    assert lid.names == ["lid.stl"]
    assert lid.settings == {"infill_sparse_density": "80", "wall_line_count": "6"}
    assert found.by_hand
    (blocked,) = found.by_hand.painted
    assert (blocked.kind, blocked.names) == (HandKind.SUPPORTS_BLOCKED, ["tee.stl"])
    (plate,) = details.plates
    assert (plate.seconds, plate.supports, plate.grams) == (None, None, None)
    assert [(one.type, one.color) for one in plate.filaments] == [("PLA", "#ffc924")]
    assert details.personal == [Personal.DATES, Personal.PROFILES]


def test_a_ufp_tells_everything_and_its_weight(tmp_path: Path) -> None:
    """It is a G-code with what a project knows."""
    details = _details(ONE, ".ufp", tmp_path)
    (plate,) = details.plates
    (filament,) = plate.filaments
    assert (plate.seconds, plate.layers, plate.grams, plate.supports) == (3124, 87, 3.98, True)
    assert (filament.type, filament.grams, filament.metres) == ("PLA", 3.98, 1.334)
    project = _slicing(_details(ONE, ".3mf", tmp_path))
    # Of its objects, a G-code only has the names.
    assert _slicing(details) == project.model_copy(update={"objects": [], "by_hand": None})
    assert (tmp_path / "plate_1.webp").exists()


@pytest.mark.parametrize("name", [ONE, TWO])
def test_a_project_is_worked_out_as_cura_does(name: str) -> None:
    """Its formulas give, for every setting, the value that Cura wrote in the other file."""
    worked_out, _ = threemf.options(FIXTURES / f"{name}.3mf")
    told = ufp.options(FIXTURES / f"{name}.ufp")
    # Neither of these is a setting: how the printer and its material are called.
    named = {cura.DEFINITION, "inherits_group", "printer_settings_id"}
    named |= {"material_brand", "material_guid", "material_type"}
    both = (worked_out.keys() & told.keys()) - named
    assert len(both) > 700
    wrong = {
        one: (worked_out[one], told[one])
        for one in both
        if not compare._same(worked_out[one], told[one])
    }
    assert wrong == {}
    # What is only in one of them is the end of a list of settings, and never how to print.
    assert worked_out.keys() <= told.keys()


@pytest.mark.parametrize("extension", KINDS)
def test_two_extruders(tmp_path: Path, extension: str) -> None:
    """One prints the objects, and the other one what holds them."""
    details = _details(TWO, extension, tmp_path)
    found = _slicing(details)
    assert (details.printer, details.nozzle) == ("Ultimaker S5", 0.4)
    assert (found.profile, found.walls, found.infill) == ("Jane Doe strong", 3, 30)
    assert found.changed == ["infill", "shells", "supports", "walls"]
    assert found.others == {"support_extruder_nr": "1"}
    assert Personal.PROFILES in details.personal
    (plate,) = details.plates
    if extension == ".gcode":
        # It does not say of which kind they are.
        assert (found.supports, plate.seconds, plate.supports) == (Supports.ON, 2121, True)
        return
    assert (found.supports, found.based_on) == (Supports.TREE, "Fast")
    assert found.filaments == [Loaded(type="PLA", profile="Ultimaker Blue PLA", nozzle=205, bed=60)]
    assert [one.type for one in plate.filaments] == ["PLA", "PLA"]
    if extension == ".ufp":
        assert [(one.grams, one.metres) for one in plate.filaments] == [(4.1, 0.519), (1.79, 0.227)]


def test_a_raft_and_what_a_script_of_cura_adds(tmp_path: Path) -> None:
    """The script "Display Info on LCD" gives the weight, the material and the names."""
    details = _details("cura-5.14.1-raft", ".gcode", tmp_path)
    found = _slicing(details)
    assert (details.printer, details.nozzle) == ("Creality Ender-3", 0.4)
    (plate,) = details.plates
    (filament,) = plate.filaments
    assert (plate.seconds, plate.grams, filament.type, filament.grams) == (1172, 3.15, "PLA", 3.15)
    assert round(filament.metres or 0, 3) == 1.055
    # The layers of a raft are written as supports, and there are none.
    assert (found.raft, found.brim, plate.supports, found.supports) == (4, "none", False, None)
    assert (found.profile, found.sequence, found.first_layer) == (
        "Standard Quality",
        "object",
        0.2,
    )
    assert (found.wall_thickness, found.shell_thickness, found.walls) == (1.2, 1, None)
    assert found.extras == ["adaptive_layers", "fuzzy_skin"]
    assert (found.outside, found.holes) == (-0.05, 0.05)
    assert plate.stops == [Stop(kind=StopKind.COLOR, height=3.45)]
    # An official profile is not a name that someone chose.
    assert details.personal == []


def test_a_gcode_where_nothing_was_changed(tmp_path: Path) -> None:
    """Nothing is written about the settings then, except by the movements."""
    lines = ("M190 S60", "M109 S210", ";LAYER:0", ";LAYER:1", "M104 S200", "M140 S55", ";LAYER:2")
    details = _read(tmp_path, ".gcode", _gcode(*lines, "M104 S0", "M140 S0"))
    found = _slicing(details)
    assert (found.partial, found.profile, found.changed) == (True, None, [])
    # Those of the first layer are not those of the others.
    assert found.filaments == [Loaded(nozzle=200, bed=55)]
    assert details.personal == []


def test_the_name_of_an_official_profile_is_not_someones(tmp_path: Path) -> None:
    """Cura writes its number next to it, in a list where it is already."""
    details = _read(tmp_path, ".gcode", _gcode(whole="layer_height = 0.1", name="Fast #2"))
    assert (_slicing(details).profile, details.personal) == ("Fast", [])
    details = _read(tmp_path, ".gcode", _gcode(whole="layer_height = 0.1", name="Fast and good"))
    assert (_slicing(details).profile, details.personal) == ("Fast and good", [Personal.PROFILES])


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        ("support_enable = True", {"supports": Supports.ON}),
        ("support_enable = False\nsupport_angle = 40", {"supports": Supports.NONE}),
        ("support_structure = tree", {"supports": None}),
        ("support_enable = True\nsupport_type = buildplate", {"supports_on_plate": True}),
        ("adhesion_type = skirt", {"brim": "none", "raft": 0}),
        ("adhesion_type = brim\nbrim_location = everywhere", {"brim": "both"}),
        ("brim_width = 5", {"brim": None, "brim_width": 5}),
        ("wall_thickness = 0", {"walls": None, "wall_thickness": 0}),
        ("wall_line_count = 2\nwall_thickness = 0.8", {"walls": 2, "wall_thickness": None}),
        ("top_layers = 6\ntop_bottom_thickness = 1", {"top_layers": 6, "shell_thickness": 1}),
        ("z_seam_type = shortest", {"seam": "nearest"}),
        ("infill_pattern = trihexagon", {"pattern": "tri-hexagon"}),
        ("magic_spiralize = True\nironing_enabled = False", {"extras": ["spiral"]}),
        ("xy_offset = 0.1\nhole_xy_offset = 0.1", {"outside": 0.1, "holes": None}),
        ("print_sequence = one_at_a_time", {"sequence": "object"}),
        ("speed_wall_0 = 30\nspeed_infill = 60", {"outer_wall_speed": 30, "infill_speed": 60}),
    ],
)
def test_what_cura_calls_otherwise(
    tmp_path: Path, changed: str, expected: dict[str, object]
) -> None:
    """In the words of the interface, and without a guess about what is not there."""
    found = _slicing(_read(tmp_path, ".gcode", _gcode(whole=changed)))
    assert {name: getattr(found, name) for name in expected} == expected


def test_a_formula_that_a_gcode_holds_is_shown_as_it_is(tmp_path: Path) -> None:
    """Someone saved it in a profile. What it needs is not in the file."""
    whole = "infill_pattern = ='grid' if 1 else 'lines'\nspeed_wall_0 = =speed_wall / 2"
    found = _slicing(_read(tmp_path, ".gcode", _gcode(whole=whole)))
    assert (found.pattern, found.outer_wall_speed, found.changed) == (None, None, [])
    assert found.others == {
        "infill_pattern": "='grid' if 1 else 'lines'",
        "speed_wall_0": "=speed_wall / 2",
    }


def test_supports_that_the_profile_had_on(tmp_path: Path) -> None:
    """A G-code does not say it, and its layers do."""
    lines = (";LAYER:0", ";TYPE:SUPPORT", "G1 X1 Y1 E1")
    found = _slicing(_read(tmp_path, ".gcode", _gcode(*lines, whole="support_angle = 40")))
    assert (found.supports, found.supports_angle) == (Supports.ON, 40)


@pytest.mark.parametrize(
    "said",
    [
        # Cut short, then not what Cura writes.
        ';SETTING_3 {"global_quality": "[general]\n',
        ";SETTING_3 []\n",
        ";SETTING_3 {}\n",
        ';SETTING_3 {"global_quality": 1}\n',
        ";SETTING_3 " + "[" * 5000 + "\n",
    ],
)
def test_settings_that_make_no_sense_are_left_out(tmp_path: Path, said: str) -> None:
    """The rest of the file is still good."""
    details = _read(tmp_path, ".gcode", _gcode() + said.encode())
    assert _slicing(details).changed == []
    assert details.plates[0].seconds == 600


def _stops(*lines: str) -> list[tuple[StopKind, float, str | None]] | None:
    layers = Layers()
    layers.take(("\n".join(lines) + "\n").encode())
    found = layers.lowest()
    return None if found is None else [(one.kind, one.height, one.message) for one in found]


GO_ON = ("G0 F300 X1 Y1 Z4.2", "G1 F600 X2 Y2 E5")


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (("M0 Put the nut in",), (StopKind.PAUSE, 4.2, "Put the nut in")),
        ((";script: PauseAtHeightRepRapFirmware.py", "M226"), (StopKind.PAUSE, 4.2, None)),
        ((";TYPE:CUSTOM----; Pause at", "M117 The nut ; to LCD"), (StopKind.PAUSE, 4.2, "The nut")),
        (("M25",), (StopKind.PAUSE, 4.2, None)),
        (("M601",), (StopKind.PAUSE, 4.2, None)),
        (("@pause now",), (StopKind.PAUSE, 4.2, None)),
        (("M600 B8",), (StopKind.COLOR, 4.2, None)),
        # A pause that was asked to change the colour.
        ((";TYPE:CUSTOM----; Pause at", "M600"), (StopKind.COLOR, 4.2, None)),
        # Another height while the nozzle waits is not the one that it goes on at.
        (("M0", "G0 F300 Z15", "G1 F300 E-2"), (StopKind.PAUSE, 4.2, None)),
    ],
)
def test_where_someone_asked_it_to_stop(
    lines: tuple[str, ...], expected: tuple[StopKind, float, str | None]
) -> None:
    """As each script and each firmware writes it."""
    assert _stops(";LAYER:0", "G0 X0 Y0 Z0.2", *lines, ";LAYER:1", *GO_ON) == [expected]


def test_what_is_not_a_stop() -> None:
    """The start of every print, its end, and what a printer shows all along."""
    assert _stops("M0 Remove the clip", "M600", ";LAYER:0", *GO_ON) == []
    assert _stops(";LAYER:0", *GO_ON, "M0 Take it out") == []
    assert _stops(";LAYER:0", "M117 1 of 5", *GO_ON, "M1000", "M250") == []
    # A layer that goes on without a new height.
    assert _stops(";LAYER:0", "G0 X0 Y0 Z0.6", "M25", "G1 X1 Y1 E1") == [
        (StopKind.PAUSE, 0.6, None)
    ]
    # Nothing is known of a file without layers.
    assert _stops("M0", *GO_ON) is None


def test_stops_and_objects_have_a_limit() -> None:
    """A file can hold as many as its author wants."""
    layers = Layers()
    each = b";MESH:part %d\nM25\nG1 X1 Y1 E1\n"
    layers.take(b";LAYER:0\n" + b"".join(each % at for at in range(300)))
    assert (len(layers.objects), len(layers.stops or [])) == (200, 200)
    layers.take(b";MESH:NONMESH\n;MESH: \n;MESH:part 1\n")
    assert len(layers.objects) == 200


def _project(folder: Path, *changes: tuple[str, str, str], name: str = ONE) -> Details:
    return _read(folder, ".3mf", _with(f"{name}.3mf", *changes))


SCRIPT, MODEL = ".global.cfg", "3dmodel.model"


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ([("pause_at = layer_no", "pause_at = height")], [(StopKind.PAUSE, 4, "Put the nut in")]),
        (
            [("pause_layer = 25", "pause_layer = 25, 50"), ("Put the nut in", "")],
            [(StopKind.PAUSE, 4.2, None), (StopKind.PAUSE, 8.2, None)],
        ),
        ([("at_height = True", "at_height = False")], []),
        ([("[PauseAtHeight]", "[SearchAndReplace]")], []),
        (
            [("[PauseAtHeight]", "[FilamentChange]"), ("pause_layer", "layer_number")],
            [(StopKind.COLOR, 4.04, None)],
        ),
        # A height that makes no sense is not told, and neither are the others.
        ([("pause_layer = 25", "pause_layer = many")], None),
        ([("pause_at = layer_no", "pause_at = height"), ("= 4.0", "= up there")], None),
    ],
)
def test_the_scripts_of_a_project_say_where_it_stops(
    tmp_path: Path,
    changes: list[tuple[str, str]],
    expected: list[tuple[StopKind, float, str | None]] | None,
) -> None:
    """Before it is sliced."""
    details = _project(tmp_path, *((SCRIPT, *one) for one in changes))
    found = details.plates[0].stops
    told = None if found is None else [(one.kind, one.height, one.message) for one in found]
    assert told == expected


@pytest.mark.parametrize(
    "setting", ["adhesion_type = raft", "adaptive_layer_height_enabled = True"]
)
def test_a_height_that_only_cura_knows_is_not_told(tmp_path: Path, setting: str) -> None:
    """A layer is not at the height that its number would give."""
    change = ("creality_cr10_jane_doe_strong.inst.cfg", "adhesion_type = brim", setting)
    details = _project(tmp_path, change)
    assert details.plates[0].stops is None
    if "raft" in setting:
        assert _slicing(details).raft == 4
        assert "raft" in _slicing(details).changed


GROUP = """<object id="{}" name="{}" type="model">
<metadatagroup>{}</metadatagroup>{}</object>"""


def test_objects_that_change_the_others_are_not_printed(tmp_path: Path) -> None:
    """Cura puts them among the others, or with the object that they are about."""

    def one(number: int, name: str, about: str = "", inside: str = "<mesh></mesh>") -> str:
        told = "".join(
            f'<metadata name="cura:{setting}">{value}</metadata>'
            for setting, _, value in (part.partition("=") for part in about.split())
        )
        return GROUP.format(number, name, told, inside)

    def of(*numbers: int) -> str:
        parts = "".join(f'<component objectid="{number}"/>' for number in numbers)
        return f"<components>{parts}</components>"

    shapes = [
        one(1, "arm"),
        one(2, "denser", "infill_mesh=True infill_sparse_density=80"),
        one(3, "hole", "cutting_mesh=True"),
        one(4, "held", "support_mesh=True"),
        one(5, "foot", "anti_overhang_mesh=False extruder_nr=1"),
        one(6, "", "anti_overhang_mesh=True"),
        # Two that move together, one of which is a group too.
        one(7, "Group", "", of(1, 8)),
        one(8, "Group", "", of(5, 6, 8, 99)),
    ]
    items = "".join(f'<item objectid="{number}"/>' for number in (2, 3, 4, 7, 1, 42))
    model = f"<model><resources>{''.join(shapes)}</resources><build>{items}</build></model>"
    with zipfile.ZipFile(io.BytesIO(archive(**{"3D/3dmodel.model": model.encode()}))) as project:
        found = cura_project.model(project, "3D/3dmodel.model")
    assert sorted(found.printed) == ["arm", "arm", "foot"]
    assert found.extruders == {1}
    assert sorted(item.name for item in found.objects) == [
        *("arm", "arm", "denser", "foot", "held", "hole")
    ]
    (held,) = (item for item in found.objects if item.name == "held")
    assert [kind for kind, _ in held.parts] == ["support_mesh"]


def test_supports_that_were_added_as_an_object(tmp_path: Path) -> None:
    """They hold the others when supports are off."""
    details = _project(
        tmp_path,
        (MODEL, "anti_overhang_mesh", "support_mesh"),
        ("creality_cr10_jane_doe_strong.inst.cfg", "support_enable = True", ""),
    )
    found = _slicing(details)
    assert found.supports == Supports.NONE
    assert found.by_hand
    assert [one.kind for one in found.by_hand.painted] == [HandKind.SUPPORTS]


def test_a_project_without_its_materials_nor_its_nozzle(tmp_path: Path) -> None:
    """What they give comes from the printer then."""
    content = _with(f"{ONE}.3mf", without=".fdm_material")
    found = _slicing(_read(tmp_path, ".3mf", content))
    assert found.filaments == [Loaded(nozzle=215, bed=60)]
    assert (found.walls, found.infill) == (4, 35)


def test_an_extruder_that_is_turned_off_does_not_print(tmp_path: Path) -> None:
    """Nor does it have a place among the filaments."""
    right = ("right #2.extruder.cfg", "position = 1", "position = 1\nenabled = False")
    details = _project(tmp_path, right, name=TWO)
    assert len(details.plates[0].filaments) == 1


def test_a_formula_that_depends_on_itself_is_unknown(tmp_path: Path) -> None:
    """And nothing else is lost."""
    details = _project(
        tmp_path,
        (
            "creality_cr10_jane_doe_strong.inst.cfg",
            "adhesion_type = brim",
            "adhesion_type = =adhesion_type\nspeed_wall_0 = =speed_infill\nspeed_infill = =1 +",
        ),
    )
    found = _slicing(details)
    assert (found.brim, found.outer_wall_speed) == (None, None)
    assert found.walls == 4


@pytest.mark.parametrize(
    "definitions",
    [
        # More settings than Cura has, then a list where there should be a name.
        json.dumps({"settings": {f"setting_{at}": {} for at in range(3001)}}),
        json.dumps([]),
        "{",
    ],
)
def test_a_project_that_makes_no_sense_is_refused(tmp_path: Path, definitions: str) -> None:
    """It says nothing, rather than something wrong."""
    content = archive(
        **{
            "3D/3dmodel.model": b"<model/>",
            "Cura/version.ini": b"[versions]\ncura_version = 5\n",
            "Cura/a.global.cfg": b"[containers]\n7 = a\n",
            "Cura/a.def.json": definitions.encode(),
        }
    )
    with pytest.raises((AttributeError, ValueError)):
        _read(tmp_path, ".3mf", content)


def test_what_is_worked_out_has_a_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Thousands of settings for dozens of extruders would take a minute."""
    monkeypatch.setattr(cura_project, "_MOST_VALUES", 100)
    with pytest.raises(ValueError, match="work out"):
        threemf.options(FIXTURES / f"{ONE}.3mf")


def test_a_model_is_read_without_its_shapes(monkeypatch: pytest.MonkeyPatch) -> None:
    """In pieces, wherever they are cut."""
    shape = '<{0}mesh><vertices><vertex x="1"/></vertices></{0}mesh>'
    corners = "<m:texture2dgroup id='3' texid='2'><m:tex2coord u='1'/></m:texture2dgroup>"
    triangle = '<triangle v1="0" pid="3" p1="0"/>'
    # The start of a triangle may be in the piece before, and never in all of them.
    painted = shape.format("").replace("</mesh>", f"{triangle * 3}</mesh>")
    inside = (
        f"<object id='1'><mesh{shape.format('')[5:]}</object>{corners}"
        f"<object id='2'/><object id='4'>{painted}</object>"
    )
    content = archive(**{"a.model": f"<model>{inside * 3}</model>".encode()})
    kept = (
        "<object id='1'></object><texture2dgroup id='3' texid='2'/><object id='2'/>"
        """<object id='4'><mesh pid="3"/></object>"""
    ) * 3
    with zipfile.ZipFile(io.BytesIO(content)) as project:
        for size in (64, 100, 1024):
            monkeypatch.setattr(cura_project, "_CHUNK", size)
            assert cura_project.skeleton(project, "a.model").decode() == f"<model>{kept}</model>"
        monkeypatch.setattr(cura_project, "_MOST_KEPT", 10)
        with pytest.raises(ValueError, match="around the shapes"):
            cura_project.skeleton(project, "a.model")


PAINTED = "cura-5.14.1-painted"


def _painted(details: Details) -> dict[HandKind, list[str]] | None:
    hand = _slicing(details).by_hand
    return hand and {one.kind: one.names for one in hand.painted}


def test_what_is_painted_in_cura(tmp_path: Path) -> None:
    """Supports, the seam and the second filament, on two objects, one of which has a blocker too.

    Cura printed these supports, although they are turned off in this project.
    """
    details = _details(PAINTED, ".3mf", tmp_path)
    assert _slicing(details).supports == Supports.NONE
    assert _painted(details) == {
        HandKind.SUPPORTS: ["tee.stl"],
        HandKind.SUPPORTS_BLOCKED: ["tee.stl"],
        HandKind.SEAM: ["tee.stl", "lid.stl"],
    }
    # Both objects are for the first extruder.
    assert len(details.plates[0].filaments) == 2


def _picture(note: str | None, points: list[tuple[int, int]], mode: str = "RGB") -> bytes:
    """What Cura makes for an object: where a point is, and what its bits say."""
    picture = Image.new(mode, (64, 32))
    for at, value in points:
        colour = value & 255, value >> 8 & 255, value >> 16
        picture.putpixel((at, 0), colour[::-1] if mode == "RGB" else value)
    words = PngInfo()
    if note is not None:
        words.add_text("Description", note)
    written = io.BytesIO()
    picture.save(written, "PNG", pnginfo=words)
    return written.getvalue()


def _paint(*pictures: bytes) -> dict[str, Paint] | None:
    """What is read on objects that have these pictures."""
    content = archive(**{f"{at}.png": one for at, one in enumerate(pictures)})
    with zipfile.ZipFile(io.BytesIO(content)) as project:
        return cura_painting.read(project, {str(at): f"{at}.png" for at in range(len(pictures))})


def test_each_use_has_its_own_bits() -> None:
    """They come in the order in which someone started to paint, and one says nothing of another."""
    found = _paint(
        _picture('{"support": [0, 1]}', [(1, 1), (2, 2)]),
        _picture(
            '{"extruder": [0, 3], "seam": [8, 9], "support": [10, 11]}', [(1, 0x402), (2, 0xA00)]
        ),
        _picture('{"support": [0, 1], "smell": [2, 3]}', [(1, 1), (3, 2), (4, 4)]),
    )
    assert found
    alone, together, other = found.values()
    held, kept = (HELD, WANTED), ("supports", REFUSED)
    assert alone.marks.keys() == {held, kept}
    assert together.marks.keys() == {held, kept, ("seam", REFUSED)}
    assert together.filaments == {0, 2}
    assert not alone.filaments
    # The same place, then another one.
    assert alone.marks[held] == together.marks[held] == other.marks[held]
    assert alone.marks[kept] == together.marks[kept] != other.marks[kept]


@pytest.mark.parametrize(
    "note",
    [
        *(None, "", "A photo", "[1]", "{}", '{"support": 1}', '{"support": [1]}'),
        *('{"support": [1, 0]}', '{"support": [-1, 0]}', '{"support": [23, 24]}'),
        *('{"support": ["a", "b"]}', '{"smell": [0, 1]}', '{"support": [0, 1]' + " " * 200 + "}"),
        "[" * 150,
    ],
)
def test_the_picture_of_an_object_may_be_no_paint(note: str | None) -> None:
    """It came with the object, from another program."""
    paint = _paint(_picture(note, [(1, 1)], "L" if note is None else "RGB"))
    assert paint == {"0": Paint()}


@pytest.mark.parametrize(
    "picture",
    [
        b"",
        b"\x89PNG and nothing more",
        _picture('{"support": [0, 1]}', [(1, 1)])[:-40],
        _picture('{"support": [7, 8]}', [(1, 1)]),
        _picture('{"support": [0, 1]}', [(1, 1)], "L"),
    ],
)
def test_a_painting_that_cannot_be_read_is_unknown(tmp_path: Path, picture: bytes) -> None:
    """And not absent: the object that can be read would look like the only one."""
    fine = _picture('{"support": [0, 1]}', [(1, 1)])
    assert _paint(fine)
    assert _paint(fine, picture) is None
    with zipfile.ZipFile(FIXTURES / f"{PAINTED}.3mf") as real:
        name = next(one for one in real.namelist() if "Textures" in one)
    without = _read(tmp_path, ".3mf", _with(f"{PAINTED}.3mf", without=name))
    assert _painted(without) is None
    assert _slicing(without).walls


def test_a_painting_has_a_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """A small file can hold huge pictures, and many of them."""
    one, two, three = (_picture('{"support": [0, 1]}', [(at, 1)]) for at in (1, 2, 3))
    monkeypatch.setattr(cura_painting, "_MOST", 2 * 64 * 32)
    # The copies of an object have the same picture, which is only looked at once.
    found = _paint(one, two, one, one)
    assert found
    assert found["0"] == found["2"] == found["3"] != found["1"]
    assert _paint(one, two, three) is None
    monkeypatch.setattr(cura_painting, "_LARGEST", 64 * 31)
    assert _paint(one) is None


MATERIAL = b"""<fdmmaterial xmlns:cura="http://www.ultimaker.com/cura">
<metadata><name><brand>Acme</brand><material>PETG</material><color>Blue</color></name>
<color_code>#0000ff</color_code><GUID>1-2</GUID></metadata>
<properties><diameter>1.75</diameter></properties>
<settings><setting key="print temperature">230</setting><setting key="unknown">1</setting>
<cura:setting key="ironing_enabled">yes</cura:setting>
<machine><machine_identifier manufacturer="Acme" product="Acme One"/>
<setting key="print temperature">235</setting>
<hotend id="AA 0.4"><setting key="print temperature">240</setting></hotend>
<hotend id="AA 0.8"><setting key="print temperature">250</setting></hotend></machine>
<machine><machine_identifier product="acme_two"/><setting key="heated bed temperature">90</setting>
</machine></settings></fdmmaterial>"""


@pytest.mark.parametrize(
    ("machine", "nozzle", "bed"),
    [
        ("", "230", None),
        ("acme_one", "235", None),
        ("acme_one_AA_0.4", "240", None),
        ("acme_two", "230", "90"),
        ("acme_onetwo", "230", None),
    ],
)
def test_a_material_has_settings_for_each_printer(
    machine: str, nozzle: str, bed: str | None
) -> None:
    """The most precise ones win, and those of the others are left out."""
    found = cura.material(MATERIAL, machine)
    assert (found.name, found.type, found.color, found.guid) == (
        "Acme Blue PETG",
        "PETG",
        "#0000ff",
        "1-2",
    )
    assert found.settings.get("default_material_print_temperature") == nozzle
    assert found.settings.get("default_material_bed_temperature") == bed
    assert (found.settings["material_diameter"], found.settings["ironing_enabled"]) == (
        "1.75",
        "True",
    )
    assert "unknown" not in found.settings


def test_a_material_with_a_name_of_its_own() -> None:
    """Which often starts with that of its brand."""
    for label, name in ((b"Acme Super", "Acme Super"), (b"Super", "Acme Super")):
        told = MATERIAL.replace(b"</name>", b"<label>" + label + b"</label></name>")
        assert cura.material(told).name == name
    generic = b"<a><brand>Generic</brand><material>PLA</material><color>Generic</color></a>"
    assert cura.material(generic).name == "Generic PLA"


def test_a_ufp_that_says_little(tmp_path: Path) -> None:
    """Of an older Cura, or of another program."""
    alone = _with(f"{ONE}.ufp", without="slicemetadata.json")
    details = _read(tmp_path, ".ufp", alone)
    found = _slicing(details)
    assert (found.partial, found.walls, details.plates[0].grams) == (True, 4, None)
    assert details.plates[0].picture
    path = tmp_path / "alone.ufp"
    path.write_bytes(alone)
    assert ufp.options(path) == {}
    # Without the file of its material, only its type is known.
    details = _read(tmp_path, ".ufp", _with(f"{ONE}.ufp", without=".fdm_material"))
    assert _slicing(details).filaments == [Loaded(type="PLA", profile="PLA", nozzle=215, bed=50)]
    details = _read(tmp_path, ".ufp", _with(f"{ONE}.ufp", without=".png"))
    assert not details.plates[0].picture


def test_a_ufp_with_an_official_profile(tmp_path: Path) -> None:
    """Nobody is named there."""
    content = _with(f"{ONE}.ufp", ("slicemetadata.json", '"Jane Doe strong"', "null"))
    details = _read(tmp_path, ".ufp", content)
    assert (_slicing(details).profile, _slicing(details).based_on) == ("Standard Quality", None)
    assert details.personal == []


def test_a_text_that_would_fill_the_memory_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Once unpacked."""
    monkeypatch.setattr(cura, "_LIMIT", 1000)
    with pytest.raises(ValueError, match="too large"):
        threemf.options(FIXTURES / f"{ONE}.3mf")


def _compare(now: Path, before: Path) -> Comparison:
    return Comparison.model_validate_json(
        compare.main(now, now.suffix, before, before.suffix),
    )


def test_two_gcodes_say_what_changed_from_the_profile(tmp_path: Path) -> None:
    """What only one of them has was left as in the profile by the other one."""
    paths = [tmp_path / name for name in ("now.gcode", "before.gcode")]
    paths[0].write_bytes(_gcode("M190 S60", whole="wall_line_count = 4\ninfill_pattern = gyroid"))
    paths[1].write_bytes(_gcode("M190 S50", whole="infill_pattern = gyroid\nretraction_amount = 5"))
    found = _compare(*paths)
    assert (found.comparable, found.partial) == (True, True)
    assert [(one.name, one.subject, one.before, one.after) for one in found.changes] == [
        ("material_bed_temperature", "bed", "50", "60"),
        ("retraction_amount", None, "5", ""),
        ("wall_line_count", "walls", "", "4"),
    ]
    # The movements only tell the temperature of one of them: that is no change of anyone.
    paths[1].write_bytes(_gcode(whole="infill_pattern = gyroid\nwall_line_count = 4"))
    assert _compare(*paths).changes == []


def test_a_gcode_and_its_project_say_the_same() -> None:
    """The one that tells less does not make the other wrong."""
    for one, other in ((".gcode", ".3mf"), (".3mf", ".gcode"), (".ufp", ".gcode")):
        found = _compare(FIXTURES / f"{ONE}{one}", FIXTURES / f"{ONE}{other}")
        assert (found.comparable, found.partial, found.changes) == (True, False, [])


def test_a_project_and_a_ufp_say_the_same(tmp_path: Path) -> None:
    """One object has settings of its own: that a G-code does not tell it is no change."""
    for name in (ONE, TWO):
        assert _compare(FIXTURES / f"{name}.3mf", FIXTURES / f"{name}.ufp").changes == []
    path = tmp_path / "thinner.3mf"
    path.write_bytes(_with(f"{ONE}.3mf", (MODEL, ">6</metadata>", ">5</metadata>")))
    (change,) = _compare(path, FIXTURES / f"{ONE}.3mf").changes
    assert (change.object, change.name, change.before, change.after) == (
        *("lid.stl", "wall_line_count"),
        *("6", "5"),
    )


def test_cura_and_another_slicer_are_not_compared() -> None:
    """Each has its own words."""
    other = FIXTURES / "prusaslicer-2.7.2-by-hand.gcode"
    assert not _compare(FIXTURES / f"{ONE}.gcode", other).comparable


def test_values_of_two_extruders() -> None:
    """One of them when they are the same, and nothing where one has none."""
    found: Settings = cura.written(
        "", cura.Profile("Fast"), [{"a": 1, "b": 2}, {"a": 1, "c": [45, -45]}], ["b"]
    )
    assert (found["a"], found["b"], found["c"]) == ("1", ["2", ""], ["", "[45, -45]"])
    assert found["filament_settings_id"] == ["", ""]
