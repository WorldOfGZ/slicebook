"""What the extension of a file says, and whether its first bytes agree."""

import zipfile
from pathlib import Path

from slicebook.core.errors import AppError, ErrorCode
from slicebook.models import FileRole
from slicebook.storage import names

_ROLES = {
    FileRole.SOURCE: "3dm blend dwg dxf f3d f3z fcstd iam iges igs ipt scad shapr skp sldasm"
    " slddrw sldprt step stp",
    FileRole.MESH: "3mf amf glb obj ply stl",
    FileRole.SLICED: "bgcode ctb gcode gcode.3mf gco goo sl1 sl1s ufp",
}
_BY_EXTENSION = {
    f".{extension}": role for role, listed in _ROLES.items() for extension in listed.split()
}

# What the interface draws (frontend/src/three/read.ts). A sliced 3MF holds movements, not a shape.
DRAWN = (".3mf", ".obj", ".stl")

_ZIP = {".3mf", ".gcode.3mf", ".f3z", ".fcstd", ".ufp"}
_TEXT = {".gcode", ".gco", ".obj"}
_START = 4096
# A binary STL: a free header, the number of triangles, then 50 bytes for each.
_STL_HEADER = 84
_STL_TRIANGLE = 50


def role_of(name: str) -> FileRole:
    """The most likely role of a file. People can correct it."""
    return _BY_EXTENSION.get(names.split(name)[1].lower(), FileRole.OTHER)


def check(path: Path, name: str) -> None:
    """Refuse a file that is not what its name says: cut short, or something else renamed.

    Only the formats that can be recognised for sure are checked.
    """
    extension = names.split(name)[1].lower()
    with path.open("rb") as file:
        start = file.read(_START)
    if extension in _ZIP:
        # The list of a ZIP is at its end, so this also finds the files that were cut short.
        right = zipfile.is_zipfile(path)
    elif extension == ".stl":
        right = _is_stl(start, path.stat().st_size)
    elif extension in {".step", ".stp"}:
        right = b"ISO-10303-21" in start
    elif extension == ".bgcode":
        right = start.startswith(b"GCDE")
    else:
        right = extension not in _TEXT or b"\0" not in start
    if not right:
        raise AppError(ErrorCode.WRONG_CONTENT, "The content does not match the extension", 422)


def _is_stl(start: bytes, size: int) -> bool:
    if start.lstrip().startswith(b"solid") and b"\0" not in start:
        return True
    triangles = int.from_bytes(start[_STL_HEADER - 4 : _STL_HEADER], "little")
    # Some programs add a few bytes at the end.
    return size >= _STL_HEADER + triangles * _STL_TRIANGLE and triangles > 0
