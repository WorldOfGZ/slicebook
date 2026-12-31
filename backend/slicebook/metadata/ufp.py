"""The ".ufp" that Cura makes for the printers of UltiMaker, and for others when asked.

It is an archive with a G-code, a picture, the materials and the value of every setting. All of it
comes from UFPWriter.py, in the plugins of Cura.
"""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from slicebook.metadata import cura, gcode
from slicebook.metadata.cura import Material, Profile
from slicebook.metadata.details import Details
from slicebook.metadata.settings import Settings

_GCODE = "3D/model.gcode"
_SAID = "Cura/slicemetadata.json"
_PICTURE = "Metadata/thumbnail.png"
_MATERIAL = ".xml.fdm_material"
# What matters of the G-code is before its movements.
_START = 3 * 1024 * 1024

type _Told = dict[str, Any]


def read(path: Path) -> tuple[Details, gcode.Pictures]:
    """Read what comes with the G-code, then the G-code itself."""
    with ZipFile(path) as archive:
        names = _names(archive)
        told = _said(archive, names)
        with archive.open(names[_GCODE]) as file:
            content = file.read(_START).decode(errors="replace").replace("\r\n", "\n")
        chosen = _settings(archive, names, told) if told else cura.of_gcode(content)
        with archive.open(names[_GCODE]) as file:
            pairs = cura.pairs(content) | _pairs(told, chosen)
            details, pictures = gcode.of_cura(content, file, pairs, chosen)
        if _PICTURE in names:
            pictures = {1: cura.take(archive, names[_PICTURE])}
            details.plates[0].picture = True
    return details, pictures


def options(path: Path) -> Settings:
    """Every setting that it was sliced with."""
    with ZipFile(path) as archive:
        names = _names(archive)
        return _settings(archive, names, _said(archive, names))


def _names(archive: ZipFile) -> dict[str, str]:
    """The name of each file, which starts with a slash or not."""
    return {name.lstrip("/"): name for name in archive.namelist()}


def _said(archive: ZipFile, names: Mapping[str, str]) -> _Told:
    return json.loads(cura.take(archive, names[_SAID])) if _SAID in names else {}


def _used(told: _Told) -> list[int]:
    """The extruders that print, from 0."""
    lengths = told.get("material", {}).get("length", [])[: cura.MOST_EXTRUDERS]
    return [at for at, length in enumerate(lengths) if length and f"extruder_{at}" in told]


def _pairs(told: _Told, chosen: Settings) -> dict[str, str]:
    """What is used of each filament, under the names of other slicers."""
    if not told:
        return {}
    about = told.get("material", {})
    types = dict(zip(_used(told), chosen.get("filament_type", []), strict=False))
    count = max(types, default=-1) + 1
    return {
        "filament used": ", ".join(f"{one:.3f}" for one in about.get("length", [])[:count]),
        "filament used [g]": ", ".join(f"{one:.2f}" for one in about.get("weight", [])[:count]),
        "filament_type": ";".join(types.get(at, "") for at in range(count)),
    }


def _settings(archive: ZipFile, names: Mapping[str, str], told: _Told) -> Settings:
    if not told:
        return {}
    whole = told.get("global", {})
    each = [told[f"extruder_{at}"] for at in _used(told)] or [{}]
    common = whole.get("all_settings", {})
    extruders = [{**common, **one.get("all_settings", {})} for one in each]
    changed = {name for one in (whole, *each) for name in one.get("changes", {})}
    about = told.get("quality", {})
    official, own = about.get("profile") or "", about.get("custom_profile")
    profile = Profile(own, official, own=True) if own else Profile(official)
    known = {
        one.guid: one
        for name in names
        if name.endswith(_MATERIAL) and (one := cura.material(cura.take(archive, names[name])))
    }
    materials = [
        known.get(
            one.get("material_guid", ""),
            Material(
                type=str(one.get("material_type", "")), name=str(one.get("material_type", ""))
            ),
        )
        for one in extruders
    ]
    return cura.written("", profile, extruders, changed, materials)
