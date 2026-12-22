"""A copy of a file without what it says about people, for public links (docs/adr/0011).

Account identifiers, authors, dates, folders of a computer, addresses and passwords of printers go.
What makes the print stays. The original is never touched.

    python -m slicebook.metadata.clean <file> <extension> <copy>
"""

import hashlib
import json
import re
import shutil
import struct
import sys
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from slicebook.metadata import limit

_BLOCK = 1024 * 1024
# One entry of an archive, once unpacked.
_LIMIT = 1024 * 1024 * 1024
_OLDEST = (1980, 1, 1, 0, 0, 0)

# Settings of a slicer that lead to someone's printer or computer.
_PRIVATE = (
    r"(?:print_?host\w*|bbl_use_printhost|physical_printer_settings_id|post_process|"
    r"printer_agent|access_code|user_id|project_id|profile_id|model_id|design_id)"
)
_SETTING = re.compile(rb"^(;\s*" + _PRIVATE.encode() + rb"\s*=).*$", re.IGNORECASE)
_GENERATED = re.compile(rb"^(;\s*generated (?:by|with) .*?) (?:on|at) \d{4}-.*$", re.IGNORECASE)
_KEY = re.compile(_PRIVATE, re.IGNORECASE)
_WRITTEN = re.compile(
    rb"(<metadata\s+name=\"(?:Designer|DesignerUserId|DesignerCover|DesignId|DesignModelId|"
    rb"DesignProfileId|DesignRegion|ProfileUserId|ProfileUserName|ProfileCover|MakerLab\w*|"
    rb"CreationDate|ModificationDate)\"[^>]*>)[^<]*(</metadata>)"
)
# key="source_file" value="C:\\Users\\someone\\arm.stl"
_FOLDERS = re.compile(rb'(key="source_file"\s+value=")[^"]*[/\\]([^"/\\]*")')

type Cleaner = Callable[[Path, Path], None]


def _line(line: bytes) -> bytes:
    """One line of G-code, or of the settings that some slicers write the same way."""
    if not line.startswith(b";"):
        return line
    body = line.rstrip(b"\r\n")
    end = line[len(body) :]
    return _GENERATED.sub(rb"\1", _SETTING.sub(rb"\1", body)) + end


def _gcode(source: Path, copy: Path) -> None:
    with source.open("rb") as reader, copy.open("wb") as writer:
        writer.writelines(_line(line) for line in reader)


def _threemf(source: Path, copy: Path) -> None:
    """The same archive, entry by entry."""
    with ZipFile(source) as old, ZipFile(copy, "w", ZIP_DEFLATED) as new:
        sums: dict[str, str] = {}
        entries = [entry for entry in old.infolist() if _belongs(entry)]
        # The sums of the G-code come after it.
        for entry in sorted(entries, key=lambda one: one.filename.lower().endswith(".md5")):
            name = entry.filename
            if entry.file_size > _LIMIT:
                raise ValueError("too large once unpacked")
            # Without its date, nor what the system of its author added.
            written = ZipInfo(name, _OLDEST)
            written.compress_type = ZIP_DEFLATED
            lower = name.lower()
            with old.open(entry) as reader, new.open(written, "w", force_zip64=True) as writer:
                if lower.endswith(".gcode"):
                    digest = hashlib.md5(usedforsecurity=False)
                    for line in reader:
                        cleaned = _line(line)
                        digest.update(cleaned)
                        writer.write(cleaned)
                    sums[lower + ".md5"] = digest.hexdigest().upper()
                elif lower in sums:
                    # Printers check it.
                    writer.write(sums[lower].encode())
                elif lower.endswith((".config", ".model")):
                    writer.write(_document(reader.read(), lower))
                else:
                    shutil.copyfileobj(reader, writer, _BLOCK)


def _belongs(entry: ZipInfo) -> bool:
    """Leave out the pictures and documents that a project carries along: photos have a position."""
    name = entry.filename.lower().lstrip("/")
    return not name.startswith("auxiliaries/") or name.startswith("auxiliaries/.thumbnails/")


def _document(content: bytes, name: str) -> bytes:
    if name.endswith(".model"):
        return _WRITTEN.sub(rb"\1\2", content)
    if content.lstrip().startswith(b"{"):
        settings = json.loads(content)
        kept = {
            key: _emptied(value) if _KEY.fullmatch(key) else value
            for key, value in settings.items()
        }
        return json.dumps(kept, ensure_ascii=False, indent=4).encode()
    if content.lstrip().startswith(b";"):
        return b"".join(_line(line) for line in content.splitlines(keepends=True))
    return _FOLDERS.sub(rb"\1\2", content)


def _emptied(value: object) -> object:
    return [] if isinstance(value, list) else ""


def _bgcode(source: Path, copy: Path) -> None:
    """The same blocks, with their settings cleaned and their sums worked out again."""
    with source.open("rb") as reader, copy.open("wb") as writer:
        header = reader.read(10)
        _magic, _version, checksum = struct.unpack("<4sIH", header)
        writer.write(header)
        while head := reader.read(8):
            kind, compression, size = struct.unpack("<HHI", head)
            if compression:
                (size,) = struct.unpack("<I", reader.read(4))
            parameters = reader.read(6 if kind == _THUMBNAIL else 2)
            data = _exactly(reader, size)
            reader.seek(4 if checksum else 0, 1)
            whole = len(data) if not compression else struct.unpack("<I", head[4:])[0]
            if kind in _SETTINGS and compression in {0, 1}:
                text = zlib.decompress(data) if compression else data
                data = b"\n".join(_ini(line) for line in text.split(b"\n"))
                compression, whole = 0, len(data)
            block = struct.pack("<HHI", kind, compression, whole)
            if compression:
                block += struct.pack("<I", len(data))
            block += parameters + data
            writer.write(block)
            if checksum:
                writer.write(struct.pack("<I", zlib.crc32(block)))


_THUMBNAIL = 5
_SETTINGS = {0, 2, 3, 4}
_INI = re.compile(rb"^(\s*(?:" + _PRIVATE.encode() + rb"|produced on)\s*=).*$", re.IGNORECASE)


def _ini(line: bytes) -> bytes:
    return _INI.sub(rb"\1", line)


def _exactly(reader: BinaryIO, size: int) -> bytes:
    data = reader.read(size)
    if len(data) != size:
        raise ValueError("cut short")
    return data


def _step(source: Path, copy: Path) -> None:
    """FILE_NAME holds the name of the author, their company, the date and often a folder."""
    with source.open("rb") as reader, copy.open("wb") as writer:
        # Strings may hold a parenthesis, so the end is the one of the statement.
        start = reader.read(_BLOCK)
        writer.write(
            re.sub(
                rb"FILE_NAME\s*\((?:'(?:[^']|'')*'|[^';])*\)\s*;",
                b"FILE_NAME('','1970-01-01T00:00:00',(''),(''),'','','');",
                start,
                count=1,
            )
        )
        shutil.copyfileobj(reader, writer, _BLOCK)


_STL_HEADER = 80


def _stl(source: Path, copy: Path) -> None:
    """The header is free text, where programs write names and folders."""
    size = source.stat().st_size
    with source.open("rb") as reader, copy.open("wb") as writer:
        reader.seek(_STL_HEADER)
        count = int.from_bytes(reader.read(4), "little")
        if size >= _STL_HEADER + 4 + count * 50 and count:
            writer.write(b"\0" * _STL_HEADER + count.to_bytes(4, "little"))
            shutil.copyfileobj(reader, writer, _BLOCK)
            return
        reader.seek(0)
        for line in reader:
            named = re.match(rb"\s*(solid|endsolid)\b", line)
            writer.write(named[1] + b"\n" if named else line)


def _obj(source: Path, copy: Path) -> None:
    """Without comments, names of objects, nor the file of materials that nobody gets."""
    with source.open("rb") as reader, copy.open("wb") as writer:
        kept = (b"v ", b"vt ", b"vn ", b"vp ", b"f ", b"l ", b"p ", b"s ")
        writer.writelines(line for line in reader if line.lstrip().startswith(kept))


_CLEANERS: dict[str, Cleaner] = {
    ".3mf": _threemf,
    ".gcode.3mf": _threemf,
    ".gcode": _gcode,
    ".gco": _gcode,
    ".bgcode": _bgcode,
    ".step": _step,
    ".stp": _step,
    ".stl": _stl,
    ".obj": _obj,
}
EXTENSIONS = frozenset(_CLEANERS)

if __name__ == "__main__":
    limit.apply()
    _CLEANERS[sys.argv[2]](Path(sys.argv[1]), Path(sys.argv[3]))
