"""The settings of a print, in the same words for every slicer.

The two files named "changed" are real: the boxes of the others, sliced from the command line with a
few settings and three profiles that "Jane Doe" would have saved.
"""

import json
import zipfile
from pathlib import Path

import pytest
from library import archive
from metadata.test_readers import FIXTURES, _read

from slicebook.metadata import clean, compare, gcode, profiles, settings, slicing
from slicebook.metadata.__main__ import main
from slicebook.metadata.details import (
    ByHand,
    Comparison,
    Details,
    Loaded,
    Personal,
    Slicing,
    Supports,
)
from slicebook.metadata.slicing import Chosen

CHANGED = ("orcaslicer-2.5.4-changed.gcode.3mf", "bambu-studio-2.9.2-changed.gcode.3mf")
ORIGINAL = {name: name.replace("-changed", "") for name in CHANGED}


def _slicing(path: Path, extension: str, folder: Path) -> Slicing:
    found = Details.model_validate_json(main(path, extension, folder)).slicing
    assert found
    return found


def _plate(name: str, folder: Path) -> Path:
    """The G-code of a project, alone."""
    path = folder / f"{name}.gcode"
    with zipfile.ZipFile(FIXTURES / name) as project:
        path.write_bytes(project.read("Metadata/plate_1.gcode"))
    return path


def _compare(now: Path, before: Path, extension: str) -> Comparison:
    return Comparison.model_validate_json(compare.main(now, extension, before, extension))


def _prusa(tmp_path: Path, **changed: str) -> Slicing:
    base = {"perimeters": "3", "layer_height": "0.2", "filament_type": "PLA"}
    lines = "\n".join(f"; {name} = {value}" for name, value in {**base, **changed}.items())
    text = f"; prusaslicer_config = begin\n{lines}\n; prusaslicer_config = end\n"
    found = _read(tmp_path, ".gcode", text.encode()).slicing
    assert found
    return found


def _orca(tmp_path: Path, **changed: object) -> Details:
    base = {"wall_loops": "2", "layer_height": "0.2", "filament_type": ["PLA"]}
    content = archive(
        **{"Metadata/project_settings.config": json.dumps({**base, **changed}).encode()}
    )
    return _read(tmp_path, ".3mf", content)


@pytest.mark.parametrize("name", CHANGED)
def test_what_departs_from_the_profile_is_told(tmp_path: Path, name: str) -> None:
    """Each slicer writes the list in its own way, and its G-code says the same as its project."""
    found = _slicing(FIXTURES / name, ".gcode.3mf", tmp_path)
    assert (found.walls, found.infill, found.pattern) == (4, 37, "grid")
    assert (found.top_layers, found.bottom_layers, found.first_layer) == (5, 3, 0.2)
    assert (found.supports, found.supports_angle, found.supports_manual) == ("tree", 30, False)
    assert (found.seam, found.brim, found.raft, found.bed) == ("aligned", "auto", 0, "cool")
    assert (found.outer_wall_speed, found.infill_speed) == (200, 270)
    # Two of the same are one.
    assert found.filaments == [Loaded(type="PLA", profile="Jane Doe PLA", nozzle=213, bed=35)]
    assert (found.profile, found.based_on) == ("Jane Doe fast", "0.20mm Standard @BBL A1M")
    assert (found.changed, found.others) == (["infill", "nozzle", "supports", "walls"], {})
    # Only the project knows what was done by hand.
    assert found.by_hand == ByHand()
    alone = found.model_copy(update={"by_hand": None})
    assert _slicing(_plate(name, tmp_path), ".gcode", tmp_path) == alone


@pytest.mark.parametrize("name", ORIGINAL.values())
def test_an_official_profile_departs_from_nothing(tmp_path: Path, name: str) -> None:
    """Nothing is said then, and nobody is named."""
    details = Details.model_validate_json(main(FIXTURES / name, ".gcode.3mf", tmp_path))
    assert details.slicing
    assert (details.slicing.changed, details.slicing.others) == ([], {})
    assert details.slicing.based_on is None
    assert Personal.PROFILES not in details.personal


def test_settings_of_the_other_real_files(tmp_path: Path) -> None:
    """A project that was not sliced, a binary G-code, and one that is cut."""
    snapmaker = _slicing(FIXTURES / "snapmaker-orca-2.4.2.3mf", ".3mf", tmp_path)
    assert snapmaker.profile == "0.20mm High Quality @Snapmaker U1 (0.4 nozzle)"
    assert (snapmaker.first_layer, snapmaker.bed) == (0.25, "textured")
    # The same eight times, and sixteen temperatures.
    (loaded,) = snapmaker.filaments
    assert (loaded.type, loaded.nozzle, loaded.bed) == ("PLA", 220, 65)
    prusa = _slicing(FIXTURES / "prusaslicer-2.7.2.bgcode", ".bgcode", tmp_path)
    assert (prusa.walls, prusa.infill, prusa.pattern) == (3, 20, "tri-hexagon")
    assert (prusa.supports, prusa.brim, prusa.profile) == ("none", "none", None)
    assert prusa.filaments == [Loaded(type="PETG", nozzle=200, bed=0)]
    cut = _slicing(FIXTURES / "snapmaker-orca-2.4.3.gcode", ".gcode", tmp_path)
    assert (cut.walls, cut.infill, cut.pattern, cut.supports) == (2, 20, None, None)


def test_a_file_that_says_nothing_of_its_settings(tmp_path: Path) -> None:
    """Cura, or a 3MF without a slicer."""
    assert (
        _read(tmp_path, ".gcode", b";Layer height: 0.12\n;Generated with Cura 5\n").slicing is None
    )
    assert _read(tmp_path, ".3mf", archive(**{"3D/3dmodel.model": b"<model/>"})).slicing is None


def test_words_of_prusaslicer(tmp_path: Path) -> None:
    """The same ones as for the others, in the end."""
    found = _prusa(
        tmp_path,
        first_layer_height="75%",
        perimeter_speed="60",
        external_perimeter_speed="50%",
        infill_speed="0",
        seam_position="rear",
        fill_density="0%",
        fill_pattern="gyroid",
        support_material="1",
        support_material_auto="0",
        support_material_style="organic",
        support_material_threshold="0",
        support_material_buildplate_only="1",
        brim_type="outer_only",
        brim_width="4",
        ironing="1",
        fuzzy_skin="external",
        spiral_vase="1",
        complete_objects="1",
        scarf_seam_placement="everywhere",
        xy_size_compensation="0",
        temperature="215,240",
        bed_temperature="60,80",
        filament_type="PLA;PETG",
        filament_settings_id='"Prusament PLA";"Jane; \\"the\\" PETG"',
        print_settings_id="Jane fast",
        printer_settings_id="Original Prusa MK4",
        inherits_cummulative='"0.20mm SPEED @MK4";"";"Generic PETG @MK4";""',
    )
    assert (found.first_layer, found.outer_wall_speed, found.infill_speed) == (0.15, 30, None)
    assert (found.seam, found.infill, found.pattern) == ("back", 0, "gyroid")
    assert (found.supports, found.supports_manual) == (Supports.TREE, True)
    assert (found.supports_angle, found.supports_on_plate) == (None, True)
    assert (found.brim, found.brim_width) == ("outer", 4)
    assert found.extras == ["ironing", "fuzzy_skin", "spiral"]
    assert (found.sequence, found.scarf, found.holes, found.outside) == ("object", True, None, None)
    assert (found.profile, found.based_on) == ("Jane fast", "0.20mm SPEED @MK4")
    assert found.filaments == [
        Loaded(type="PLA", profile="Prusament PLA", nozzle=215, bed=60),
        Loaded(type="PETG", profile='Jane; "the" PETG', nozzle=240, bed=80),
    ]
    assert _prusa(tmp_path, brim_type="outer_only", brim_width="0").brim == "none"
    assert _prusa(tmp_path, first_layer_height="50%", layer_height="0").first_layer is None


def test_a_project_of_prusaslicer(tmp_path: Path) -> None:
    """The same lines as its G-code, in a file of their own. An object has its own walls."""
    lines = b"; generated by PrusaSlicer 2.9.0\r\n\r\n; layer_height = 0.15\r\n; perimeters = 2\r\n"
    parts = (
        b'<config><object id="1"><metadata type="object" key="name" value="arm"/>'
        b'<metadata type="object" key="perimeters" value="6"/></object></config>'
    )
    files = {"Metadata/Slic3r_PE.config": lines, "Metadata/Slic3r_PE_model.config": parts}
    details = _read(tmp_path, ".3mf", archive(**files))
    assert details.slicing
    assert (details.layer_height, details.slicing.walls) == (0.15, 2)
    (own,) = details.slicing.objects
    assert (own.names, own.settings) == (["arm"], {"perimeters": "6"})


def test_only_the_filaments_that_print_are_told(tmp_path: Path) -> None:
    """A printer may have eight of them loaded."""
    pairs = {
        "wall_loops": "2",
        "filament_type": "PLA;PETG;TPU",
        "filament_settings_id": '"A @U1";"B @U1";"C @U1"',
        # One for each kind of nozzle.
        "nozzle_temperature": "210,215,240,245,220,225",
        "filament_self_index": "1,1,2,2,3,3",
        "curr_bed_type": "Textured PEI Plate",
        "textured_plate_temp": "60,70,35",
    }
    found = slicing.describe({**pairs}, {1})
    assert found
    assert found.filaments == [Loaded(type="PETG", profile="B @U1", nozzle=240, bed=70)]
    found = slicing.describe({**pairs, "filament_self_index": '"1";"1";"2";"2";"3";"3"'})
    assert found
    assert [one.nozzle for one in found.filaments] == [210, 240, 220]


def test_what_cannot_be_seen_is_told_apart(tmp_path: Path) -> None:
    """A mark next to what looks the same would be a mystery."""
    details = _orca(
        tmp_path,
        enable_support="0",
        support_threshold_angle="45",
        brim_type="auto_brim",
        brim_width="8",
        curr_bed_type="Cool Plate",
        cool_plate_temp=["40"],
        hot_plate_temp=["70"],
        layer_height="0.24",
        machine_start_gcode="G28\nG1",
        notes="for Jane",
        support_threshold_overlap="50%",
        different_settings_to_system=[
            "layer_height;brim_width;support_threshold_angle;support_threshold_overlap;notes;gone",
            "cool_plate_temp;hot_plate_temp",
            "machine_start_gcode",
        ],
    )
    assert details.slicing
    assert details.slicing.changed == ["bed", "layer_height"]
    assert details.slicing.others == {
        "brim_width": "8",
        "hot_plate_temp": "70",
        "machine_start_gcode": None,
        "support_threshold_angle": "45",
        "support_threshold_overlap": "50%",
    }


def test_settings_that_are_only_told_when_they_matter(tmp_path: Path) -> None:
    """What is off and was changed is in the list of the others, or nobody would see it."""
    changed = {
        "seam_slope_type": "none",
        "xy_hole_compensation": "0",
        "xy_contour_compensation": "0",
        "support_top_z_distance": "0.15",
        "wall_generator": "classic",
        "print_sequence": "by layer",
    }
    departs = {"different_settings_to_system": [";".join(changed), "", ""]}
    found = _orca(tmp_path, enable_support="0", **changed, **departs).slicing
    assert found
    assert (found.scarf, found.holes, found.outside, found.support_gap) == (False, None, None, 0.15)
    assert (found.generator, found.sequence) == ("classic", "layer")
    assert found.changed == ["sequence", "walls"]
    assert sorted(found.others) == sorted({*changed} - {"wall_generator", "print_sequence"})
    on = {
        **changed,
        "seam_slope_type": "external",
        "xy_hole_compensation": "0.1",
        "xy_contour_compensation": "-0.05",
        "print_sequence": "by object",
        "support_interface_top_layers": "3",
    }
    found = _orca(tmp_path, enable_support="1", **on, **departs).slicing
    assert found
    assert (found.scarf, found.holes, found.outside) == (True, 0.1, -0.05)
    assert (found.sequence, found.support_interface) == ("object", 3)
    assert found.changed == ["seam", "sequence", "sizes", "support_gap", "walls"]
    assert found.others == {}


def test_a_printer_with_a_single_plate_has_no_smooth_one(tmp_path: Path) -> None:
    """Slicers call it so, whatever it is made of."""
    plate = {
        "curr_bed_type": "High Temp Plate",
        "hot_plate_temp": ["65"],
        "nozzle_temperature": ["210"],
    }
    single = _orca(tmp_path, **plate, filament_settings_id=["PLA @E3"], support_multi_bed_types="0")
    several = _orca(tmp_path, **plate, filament_settings_id=["PLA @E3"])
    assert single.slicing
    assert several.slicing
    assert (single.slicing.bed, several.slicing.bed) == (None, "smooth")
    assert single.slicing.filaments == several.slicing.filaments
    assert single.slicing.filaments[0].bed == 65


def test_objects_with_settings_of_their_own(tmp_path: Path) -> None:
    """Once for those that have the same. What is no setting stays out."""
    chosen = {
        "wall_loops": "2",
        "sparse_infill_density": "15%",
        "enable_support": "0",
        "print_settings_id": "0.20mm @X1",
    }

    def item(name: str, tag: str = "object", **own: str) -> str:
        metadata = "".join(f'<metadata key="{key}" value="{own[key]}"/>' for key in own)
        return f'<{tag} id="1"><metadata key="name" value="{name}"/>{metadata}</{tag}>'

    parts = "".join(
        (
            item("hook", wall_loops="6", extruder="1", print_settings_id="Jane"),
            item("hook", wall_loops="6"),
            item("ring", wall_loops="6"),
            item("box", source_file="a.stl"),
            item("rib", "part", sparse_infill_density="80%"),
            '<plate><metadata key="wall_loops" value="9"/></plate>',
        )
    )

    def project(content: str) -> Path:
        path = tmp_path / f"{len(content)}.3mf"
        files = {
            "Metadata/project_settings.config": json.dumps(chosen).encode(),
            "Metadata/model_settings.config": f"<config>{content}</config>".encode(),
        }
        path.write_bytes(archive(**files))
        return path

    with_own, without = project(parts), project(item("ring"))
    own = _slicing(with_own, ".3mf", tmp_path).objects
    assert [(one.names, one.settings) for one in own] == [
        (["hook", "ring"], {"wall_loops": "6"}),
        (["rib"], {"sparse_infill_density": "80%"}),
    ]
    found = _compare(with_own, without, ".3mf")
    assert [(one.object, one.name, one.before, one.after) for one in found.changes] == [
        ("hook", "wall_loops", "2", "6"),
        ("hook (2)", "wall_loops", "2", "6"),
        ("rib", "sparse_infill_density", "15%", "80%"),
        ("ring", "wall_loops", "2", "6"),
    ]
    assert all(one.subject is None for one in found.changes)


@pytest.mark.parametrize(
    ("before", "now", "said"),
    [
        ({}, {"enable_support": "1"}, [("enable_support", "0", "1")]),
        ({"enable_support": "1"}, {}, [("enable_support", "1", "0")]),
        (
            {"enable_support": "1"},
            {"enable_support": "1", "support_type": "normal(manual)"},
            [("support_type", "tree(auto)", "normal(manual)")],
        ),
        ({}, {"support_threshold_angle": "45"}, [("support_threshold_angle", "30", "45")]),
        ({}, {"support_on_build_plate_only": "1"}, [("support_on_build_plate_only", "0", "1")]),
    ],
)
def test_supports_that_change_between_two_versions(
    tmp_path: Path, before: dict[str, str], now: dict[str, str], said: list[tuple[str, str, str]]
) -> None:
    """In the project and in the G-code, whichever of their settings it is."""
    base = {
        "wall_loops": "2",
        "enable_support": "0",
        "support_type": "tree(auto)",
        "support_threshold_angle": "30",
        "support_on_build_plate_only": "0",
    }
    for extension in (".3mf", ".gcode"):
        paths: list[Path] = []
        for name, chosen in (("before", {**base, **before}), ("now", {**base, **now})):
            path = tmp_path / f"{name}{extension}"
            lines = "".join(f"; {key} = {value}\n" for key, value in chosen.items())
            path.write_bytes(
                archive(**{"Metadata/project_settings.config": json.dumps(chosen).encode()})
                if extension == ".3mf"
                else f"; CONFIG_BLOCK_START\n{lines}; CONFIG_BLOCK_END\n".encode()
            )
            paths.append(path)
        found = _compare(paths[1], paths[0], extension)
        assert found.comparable
        assert [(one.name, one.before, one.after) for one in found.changes] == said
        assert {one.subject for one in found.changes} == {"supports"}


def test_supports_of_one_object_change_between_two_versions(tmp_path: Path) -> None:
    """The file says that it has none, and one of its objects does."""

    def project(name: str, own: str) -> Path:
        path = tmp_path / f"{name}.3mf"
        chosen = {"wall_loops": "2", "enable_support": "0"}
        item = f'<object id="1"><metadata key="name" value="hook"/>{own}</object>'
        files = {
            "Metadata/project_settings.config": json.dumps(chosen).encode(),
            "Metadata/model_settings.config": f"<config>{item}</config>".encode(),
        }
        path.write_bytes(archive(**files))
        return path

    held = project("now", '<metadata key="enable_support" value="1"/>')
    (change,) = _compare(held, project("before", ""), ".3mf").changes
    assert (change.name, change.object, change.before, change.after) == (
        "enable_support",
        "hook",
        "0",
        "1",
    )
    found = _slicing(held, ".3mf", tmp_path)
    assert found.supports == Supports.NONE
    assert [(one.names, one.settings) for one in found.objects] == [
        (["hook"], {"enable_support": "1"})
    ]


def test_a_long_list_of_objects_is_cut() -> None:
    """The settings of a file go with every page that shows it."""
    chosen: settings.Settings = {"wall_loops": "2"}
    own = [Chosen(f"part {number}", {"wall_loops": str(number)}) for number in range(40)]
    assert len(slicing.objects(chosen, own)) == 30
    same = [Chosen(f"part {number}", {"wall_loops": "3"}) for number in range(40)]
    (found,) = slicing.objects(chosen, same)
    assert len(found.names) == 30


def test_two_prints_that_only_differ_by_their_infill(tmp_path: Path) -> None:
    """What the whole comparison is for. Checked by hand with pairs that each slicer wrote."""
    for name in CHANGED:
        now = _plate(name, tmp_path)
        text = now.read_text(encoding="utf-8")
        assert text.count("; sparse_infill_density = 37%\n") == 1
        before = tmp_path / "before.gcode"
        before.write_text(text.replace("density = 37%", "density = 15%"), encoding="utf-8")
        found = _compare(now, before, ".gcode")
        assert found.comparable
        assert found.more == 0
        (change,) = found.changes
        assert (change.name, change.subject) == ("sparse_infill_density", "infill")
        assert (change.before, change.after) == ("15%", "37%")


def test_all_the_settings_are_compared(tmp_path: Path) -> None:
    """Whether the interface knows them or not. The names of profiles are no settings."""
    name = "bambu-studio-2.9.2-changed.gcode.3mf"
    found = _compare(FIXTURES / name, FIXTURES / ORIGINAL[name], ".gcode.3mf")
    assert [(one.name, one.subject) for one in found.changes] == [
        ("enable_support", "supports"),
        ("nozzle_temperature", "nozzle"),
        ("sparse_infill_density", "infill"),
        ("wall_loops", "walls"),
    ]
    itself = _compare(FIXTURES / name, FIXTURES / name, ".gcode.3mf")
    assert itself == Comparison(comparable=True)


def test_what_a_slicer_writes_differently_is_the_same() -> None:
    """Numbers, copies of a single value, and settings that the older one did not have."""
    before: settings.Settings = {"wall_loops": "2", "a": "0.20", "b": ["1", "1"], "c": "x"}
    now: settings.Settings = {"wall_loops": "2", "a": "0.2", "b": "1", "c": "x", "new": "1"}
    assert compare.compare((now, {}), (before, {})) == Comparison(comparable=True)
    many: settings.Settings = {f"s{number}": "1" for number in range(250)}
    other = {name: "2" for name in many}
    found = compare.compare(({**now, **many}, {}), ({**before, **other}, {}))
    assert (len(found.changes), found.more) == (200, 50)


def test_slicers_with_their_own_words_are_not_compared() -> None:
    """Saying that the rest is the same would be wrong."""
    orca: settings.Settings = {"wall_loops": "2"}
    for before in ({"perimeters": "2"}, {}):
        assert not compare.compare((orca, {}), ({**before}, {})).comparable
        assert not compare.compare(({**before}, {}), (orca, {})).comparable


def test_lists_as_slicers_write_them() -> None:
    """Names are quoted, unless they are plain."""
    assert settings.texts('"a;b";c;"d ""') == ["a;b", "c", '"d ""']
    assert settings.texts(";;") == ["", "", ""]
    assert settings.texts('"C:\\\\x \\"y\\"";') == ['C:\\x "y"', ""]
    names = ['say "hi"', "a;b", "back\\slash", ""]
    assert settings.texts(settings.written(names)) == names
    assert settings.values("1,1,1") == ["1"]
    assert settings.values(None) == []
    assert settings.number(["1", "x"], 1) is None
    assert settings.number("4,5", 7) is None


def test_settings_without_marks_are_still_found() -> None:
    """Those of an old slicer. With marks, what is outside is no setting."""
    assert settings.lines("; perimeters = 2\nG1 X1\n; filament used [mm] = 9\n") == {
        "perimeters": "2"
    }
    marked = "; a = 1\n; CONFIG_BLOCK_START\n; b = 2\n; b = 3\n; CONFIG_BLOCK_END\n; c = 4\n"
    assert settings.lines(marked) == {"b": "2"}
    assert settings.lines(marked.partition("; CONFIG_BLOCK_END")[0]) == {"b": "2"}


@pytest.mark.parametrize("name", CHANGED)
def test_a_public_copy_has_the_names_of_official_profiles(tmp_path: Path, name: str) -> None:
    """In the project and in its G-code. How it prints stays the same."""
    copy = tmp_path / "clean.gcode.3mf"
    clean._CLEANERS[".gcode.3mf"](FIXTURES / name, copy)
    with zipfile.ZipFile(copy) as cleaned:
        assert not any(b"Jane" in cleaned.read(entry) for entry in cleaned.namelist())
    details = Details.model_validate_json(main(copy, ".gcode.3mf", tmp_path))
    assert details.personal == []
    assert details.slicing
    assert details.slicing.profile == "0.20mm Standard @BBL A1M"
    assert details.slicing.filaments[0].profile == "Bambu PLA Basic @BBL A1M"
    assert details.slicing.based_on is None
    assert details.slicing.changed == ["infill", "nozzle", "supports", "walls"]
    assert _compare(copy, FIXTURES / name, ".gcode.3mf") == Comparison(comparable=True)
    alone = tmp_path / "alone.gcode"
    clean._CLEANERS[".gcode"](_plate(name, tmp_path), alone)
    assert b"Jane" not in alone.read_bytes()
    with zipfile.ZipFile(copy) as cleaned:
        assert cleaned.read("Metadata/plate_1.gcode") == alone.read_bytes()


def test_a_name_goes_from_a_binary_gcode_and_from_prusaslicer(tmp_path: Path) -> None:
    """Where nothing tells an official name from another one, it goes too."""
    lines = (
        "; print_settings_id = Jane fast\n; perimeters = 2\n"
        '; filament_settings_id = "Jane; PLA";"Prusament PLA"\n'
        "; printer_settings_id = Jane MK4\n; printer_model = MK4\n"
        '; inherits_cummulative = "0.2 @MK4";"Generic PLA @MK4";"";""\n; notes = for Jane\n'
    )
    source, copy = tmp_path / "source", tmp_path / "copy"
    source.write_bytes(lines.encode())
    clean._CLEANERS[".gcode"](source, copy)
    assert copy.read_text(encoding="utf-8").splitlines()[:4] == [
        "; print_settings_id = 0.2 @MK4",
        "; perimeters = 2",
        '; filament_settings_id = "Generic PLA @MK4";""',
        "; printer_settings_id = ",
    ]
    # Without the space, PrusaSlicer 2.7.2 stops when it opens the project.
    assert copy.read_text(encoding="utf-8").endswith("\n; notes = \n")
    source.write_bytes(archive(**{"Metadata/Slic3r_PE.config": lines.encode()}))
    clean._CLEANERS[".3mf"](source, copy)
    with zipfile.ZipFile(copy) as cleaned:
        assert b"Jane" not in cleaned.read("Metadata/Slic3r_PE.config")


def test_a_filament_that_looks_like_a_name_changes_nothing_else(tmp_path: Path) -> None:
    """Only the settings that hold names of profiles are written again."""
    before = {
        "wall_loops": "2",
        "filament_type": ["PLA", "PLA"],
        "filament_settings_id": ["PLA", "Jane @X1"],
        "filament_ids": ["GFA00", "P1a2b3c4"],
        "print_settings_id": "0.2 @X1",
        "printer_settings_id": "Jane printer",
        "printer_model": "Bambu Lab X1",
        "inherits_group": ["", "Generic PLA @X1", "", "Bambu Lab X1 0.4 nozzle"],
        "print_compatible_printers": ["Jane printer", "Other"],
        "compatible_prints": ["Jane @X1"],
        "default_print_profile": "0.2 @X1",
        "a" * 90 + "_settings_id": "PLA",
    }
    source, copy = tmp_path / "source", tmp_path / "copy"
    embedded = {f"Metadata/{kind}_settings_1.config": b"{}" for kind in ("filament", "process")}
    settings_file = {"Metadata/project_settings.config": json.dumps(before).encode()}
    source.write_bytes(archive(**settings_file, **embedded))
    clean._CLEANERS[".3mf"](source, copy)
    with zipfile.ZipFile(copy) as cleaned:
        assert cleaned.namelist() == ["Metadata/project_settings.config"]
        after = json.loads(cleaned.read("Metadata/project_settings.config"))
    assert after == {
        **before,
        "filament_settings_id": ["Generic PLA @X1", ""],
        "printer_settings_id": "Bambu Lab X1 0.4 nozzle",
        "print_compatible_printers": ["Bambu Lab X1 0.4 nozzle", "Other"],
        "compatible_prints": [],
    }


def test_a_profile_is_only_said_to_be_personal_when_the_file_tells_it() -> None:
    """A warning on every file of PrusaSlicer would be no warning."""
    found: settings.Settings = {"print_settings_id": "0.2 QUALITY", "inherits_group": '"";"b"'}
    assert profiles.personal(found) == {}
    assert profiles.doubtful(found) == {"0.2 QUALITY": ""}
    found = {"print_settings_id": "mine", "inherits_group": '"0.2 @X1";""'}
    assert profiles.personal(found) == {"mine": "0.2 @X1"}


def test_the_whole_of_a_gcode_is_not_read(tmp_path: Path) -> None:
    """Its settings are at one end or at the other."""
    movements = b"G1 X1 Y1 E1\n" * 600_000
    block = b"; CONFIG_BLOCK_START\n; wall_loops = 7\n; CONFIG_BLOCK_END\n"
    path = tmp_path / "long.gcode"
    for content in (block + movements, movements + block):
        path.write_bytes(content)
        assert gcode.options(path) == {"wall_loops": "7"}
