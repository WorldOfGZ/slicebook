"""A copy of a file without what it says about people, for public links (docs/adr/0011).

Account identifiers, authors, dates, folders of a computer, addresses and passwords of printers go,
and so do the position and the camera of a photo. What makes the print stays. A profile that
someone named takes the name of the official one that it comes from (metadata/profiles.py). The
original is never touched.

    python -m slicebook.metadata.clean <file> <extension> <copy>
"""

import hashlib
import json
import re
import shutil
import struct
import sys
import zlib
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from contextlib import suppress
from pathlib import Path
from typing import IO, Any, BinaryIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from slicebook.metadata import cura_painting, limit, packed, profiles, threemf
from slicebook.metadata.settings import LONGEST_NAME, NAMED, PRIVATE

_BLOCK = 1024 * 1024
# The description of a model, with its pictures. One that goes on has no end.
_LONGEST_METADATA = 8 * _BLOCK
# One entry of an archive, once unpacked.
_LIMIT = 1024 * 1024 * 1024
# Longer than the start of what is looked for in a large text.
_HALF = 64
_OLDEST = (1980, 1, 1, 0, 0, 0)

_SETTING = re.compile(rb"^(;\s*" + PRIVATE.encode() + rb"\s*=)(.*)$", re.IGNORECASE)
# In the notes of a printer, what the profiles of PrusaSlicer look for to know which one it is.
_PRINTER_NOTES = "printer_notes"
_WORDS = re.compile(rb"PRINTER_[A-Z0-9_]+")
# A profile of Cura, whole and with its name, which it writes at the end of a G-code. Its script
# "Display Info on LCD" writes that name too, and the one that someone gave to the printer.
_CURA = re.compile(rb";(?:SETTING_\d+ |Custom Quality Name\s*+:)")
_CURA_PRINTER = re.compile(rb"^(;TARGET_MACHINE\.NAME:(?:[^ ]| (?!/ ))*+) / .*$")
_GENERATED = re.compile(rb"^(;\s*generated (?:by|with) .*?) (?:on|at) \d{4}-.*$", re.IGNORECASE)
_KEY = re.compile(PRIVATE, re.IGNORECASE)
_NAMED_KEY = re.compile(NAMED)
_NAMED = re.compile(r"((?:;\s*+)?(?=\w{1,80}+\s*+=)(" + NAMED + r")\s*+=\s*+)(.*)")
# What tells where the name of a profile comes from, and what someone wrote in it.
_TELLING = re.compile(
    rb"(?:;\s*+)?(\w*settings_id|inherits_\w+|filament_ids|printer_model|"
    rb"(?:filament_|printer_)?notes)\s*+=\s*+(.*)"
)
_NOTES = ("notes", "filament_notes", "printer_notes")
# Those of filaments are a list: "one";"two"
_BETWEEN = re.compile(r'"\s*+[;,]\s*+"')
_ESCAPED = re.compile(r"\\(.)", re.DOTALL)
# What the printer shows on its screen.
_MESSAGE = b"M117"
# Whole profiles that someone saved, next to the settings that they gave.
_EMBEDDED = re.compile(
    r"metadata/(?:print_setting|process_settings|filament_settings|machine_settings)_\d+\.config"
)
# Every expression below reads what strangers send. None may read the same text twice: each part
# ends where the next one starts, "*+" and "(?>" never come back, and nothing goes past the start of
# another match. tests/metadata/test_traps.py measures it.
#
# Programs write the same thing in several ways: other attributes, other quotes, a prefix.
_WRITTEN = re.compile(
    rb"(<(?:\w+:)?metadata\b(?>[^<>]*?\bname\s*=\s*([\"'])\s*(?:\w+:)?(?:Designer|DesignerUserId|"
    rb"DesignerCover|DesignId|DesignModelId|DesignProfileId|DesignRegion|ProfileUserId|"
    rb"ProfileUserName|ProfileCover|MakerLab\w*|Copyright|CreationDate|ModificationDate)\s*\2)"
    rb"[^<>]*+>)"
    # Up to its own end, whatever the text quotes.
    rb"(?:[^<]|<(?!/?(?:\w+:)?metadata\b))*+(</)",
    re.IGNORECASE,
)
_METADATA = re.compile(rb"<(?:\w+:)?metadata\b", re.IGNORECASE)
_METADATA_END = re.compile(
    rb"(?:[^<>/]|/(?!>))*+/>|(?:[^<]|<(?!/(?:\w+:)?metadata\b))*+</(?:\w+:)?metadata",
    re.IGNORECASE,
)
# The properties of an office document, which some programs put in a 3MF: author, company, dates.
_PROPERTIES = re.compile(r"(?:^|/)docprops/[^/]*\.xml$|\.psmdcp$")
_TEXT = re.compile(rb">[^<]++(<|\Z)")
_PICTURES = (".jpg", ".jpeg", ".png")
# What a project is made of, and what is looked at here. The rest may be anything: the profiles that
# Cura saves, the drawing that a text was made from. Nobody can say that it names no one.
_KNOWN = re.compile(
    r"\[content_types\]\.xml|(?:[^/]+/)*_rels/[^/]*\.rels|"
    r".*\.(?:model|gcode|gcode\.md5|config|jpe?g|png)|"
    r"metadata/(?:plate_\d+|filament_sequence)\.json|"
    r"metadata/(?:prusa_slicer_|slic3r_pe_)?(?:layer_heights_profile|layer_config_ranges|"
    r"custom_gcode_per_layer|custom_gcode_per_print_z|cut_information|brim_ear_points|"
    r"wipe_tower_information|sla_support_points|sla_drain_holes)\.(?:txt|xml)"
)
# The start of a place on a computer. Only the name of the file is told.
_PLACE = r"(?:[a-z]:[/\\]|\\\\\w|/(?:home|users|root|volumes|media|mnt|private|tmp|var|opt)/)"
_PLACED = re.compile(r"\A\s*+" + _PLACE + r"(?:.*[/\\])?", re.IGNORECASE)
_PLACED_LINE = re.compile(
    rb'\A((?:;\s*+)?\w{1,80}+\s*+=\s*+"?)' + _PLACE.encode() + rb"(?:.*[/\\])?", re.IGNORECASE
)
# key="source_file" value="C:\\Users\\someone\\arm.stl"
_FOLDERS = re.compile(
    rb'(key="source_file"\s+value=")[^"]*[/\\]|'
    rb"(=\s*+([\"']))" + _PLACE.encode() + rb"(?:(?:(?!\3)[^<>])*[/\\])?",
    re.IGNORECASE,
)

type Cleaner = Callable[[Path, Path], None]
type Names = dict[str, str]


class _People:
    """What the settings say of someone, and that is written in other places too."""

    def __init__(self, lines: Iterable[bytes] = ()) -> None:
        self.told: dict[str, str] = {}
        for line in lines:
            # Most lines are movements.
            if b"=" in line and (told := _TELLING.match(line)):
                self.told.setdefault(told[1].decode(), told[2].decode(errors="replace").strip())
        # What replaces the names of profiles. It is told after some of them.
        self.names = profiles.doubtful({**self.told})
        # PrusaSlicer writes the notes of a print again at the start of the G-code, and Slic3r all
        # of them.
        self.notes = {line for name in _NOTES for line in _noted(self.told.get(name, ""))}
        longest = sorted(self.names, key=len, reverse=True)
        self._shown = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, longest))})(?!\w)")

    def message(self, line: bytes) -> bytes:
        """What the start of a print may show: the name of its profile."""
        if not self.names:
            return line
        said = line.decode(errors="surrogateescape")
        shown = self._shown.sub(lambda one: self.names[one[0]], said)
        return shown.encode(errors="surrogateescape")


def _noted(value: str) -> Iterator[bytes]:
    """Each line of the notes of a setting."""
    for note in _BETWEEN.split(value.strip('"')):
        whole = _ESCAPED.sub(lambda one: "\n" if one[1] in "nr" else one[1], note)
        yield from (line.strip().encode() for line in whole.splitlines() if line.strip())


def _line(line: bytes, people: _People) -> bytes:
    """One line of G-code, or of the settings that some slicers write the same way."""
    if not line.startswith(b";"):
        return people.message(line) if line.startswith(_MESSAGE) else line
    if _CURA.match(line) or line[1:].strip() in people.notes:
        return b""
    body = line.rstrip(b"\r\n")
    end = line[len(body) :]
    # PrusaSlicer stops at once on a project whose empty settings have no space after the sign.
    cleaned = _GENERATED.sub(rb"\1", _SETTING.sub(lambda one: one[1] + b" " + _words(one), body))
    cleaned = _CURA_PRINTER.sub(rb"\1", cleaned)
    return _renamed(_PLACED_LINE.sub(rb"\1", cleaned), people.names) + end


def _words(setting: re.Match[bytes]) -> bytes:
    """What is left of a private setting: nothing, or the words that say which printer it is."""
    if not setting[1].lower().rstrip(b" \t=").endswith(_PRINTER_NOTES.encode()):
        return b""
    return rb"\n".join(_WORDS.findall(setting[2]))


def _renamed(line: bytes, names: Names) -> bytes:
    """A setting that names a profile, with the name that anyone may see."""
    if not names or b"=" not in line:
        return line
    setting = _NAMED.fullmatch(line.decode(errors="replace"))
    if setting is None:
        return line
    value = profiles.renamed(setting[2], setting[3].strip(), names)
    return f"{setting[1]}{value}".encode()


def _gcode(source: Path, copy: Path) -> None:
    with source.open("rb") as reader, copy.open("wb") as writer:
        people = _People(reader)
        reader.seek(0)
        writer.writelines(_line(line, people) for line in reader)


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
                    with old.open(entry) as first:
                        people = _People(first)
                    digest = hashlib.md5(usedforsecurity=False)
                    for line in reader:
                        cleaned = _line(line, people)
                        digest.update(cleaned)
                        writer.write(cleaned)
                    sums[lower + ".md5"] = digest.hexdigest().upper()
                elif lower.endswith(".md5"):
                    # Printers check it.
                    writer.write(sums.get(lower, "").encode())
                elif lower.endswith(".model"):
                    _model(reader, writer)
                elif lower.endswith(".config"):
                    writer.write(_settings(reader.read()))
                elif _PROPERTIES.search(lower):
                    writer.write(_TEXT.sub(rb">\1", reader.read()))
                elif lower.endswith(_PICTURES):
                    writer.write(_picture(reader.read()))
                else:
                    shutil.copyfileobj(reader, writer, _BLOCK)


def _belongs(entry: ZipInfo) -> bool:
    """Leave out the pictures and documents that a project carries along: photos have a position.

    And the profiles that someone saved: their settings are in those of the project.
    """
    name = entry.filename.lower().lstrip("/")
    if _EMBEDDED.fullmatch(name) or not (_KNOWN.fullmatch(name) or _PROPERTIES.search(name)):
        return False
    return not name.startswith("auxiliaries/") or name.startswith("auxiliaries/.thumbnails/")


def _model(reader: IO[bytes], writer: IO[bytes]) -> None:
    """It can take hundreds of megabytes: read in pieces, that never cut what is replaced."""
    left = b""
    while piece := reader.read(_BLOCK):
        left += piece
        if left.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise ValueError("written in another way")
        # Up to the last metadata, or before it when its end is still to come. And not the last few
        # bytes, which may be the start of another one, or of an end.
        safe = max(0, len(left) - _HALF)
        last = deque(_METADATA.finditer(left), maxlen=1)
        ended = _METADATA_END.match(left, last[0].end()) if last else None
        cut = max(safe, ended.end()) if ended else last[0].start() if last else safe
        writer.write(_WRITTEN.sub(rb"\1\3", left[:cut]))
        left = left[cut:]
        if len(left) > _LONGEST_METADATA:
            raise ValueError("a metadata without an end")
    writer.write(_WRITTEN.sub(rb"\1\3", left))


def _picture(content: bytes) -> bytes:
    """A texture or a thumbnail, without the position, the date and the camera of a photo."""
    if content.startswith(b"\xff\xd8"):
        return _jpeg(content)
    # Something else under that name is not a picture that any slicer shows.
    return _png(content) if content.startswith(_PNG) else b""


_JPEG_END, _JPEG_SCAN = 0xD9, 0xDA
# What draws the picture: its size, its tables, how often it starts again.
_JPEG_PARTS = {*range(0xC0, 0xD0), *range(0xDA, 0xE0)}
# And what programs write next to it, as far as it says how to show it: its size, its colours.
_JPEG_SAID = {0xE0: b"JFIF\0", 0xE2: b"ICC_PROFILE\0", 0xEE: b"Adobe"}
_AFTER_SCAN = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")


def _jpeg(content: bytes) -> bytes:
    """The same picture, to the last point: only what programs write next to it goes."""
    kept, at = bytearray(content[:2]), 2
    while at + 4 <= len(content):
        if content[at] != 0xFF:  # noqa: PLR2004 - what every segment starts with
            break
        kind = content[at + 1]
        if kind == 0xFF:  # noqa: PLR2004 - there may be several of them before its name
            at += 1
            continue
        if kind == _JPEG_END:
            break
        end = at + 2 + int.from_bytes(content[at + 2 : at + 4])
        if kind == _JPEG_SCAN:
            following = _AFTER_SCAN.search(content, end)
            end = following.start() if following else len(content)
        segment = content[at:end]
        said = _JPEG_SAID.get(kind)
        if kind in _JPEG_PARTS or (said and segment[4:].startswith(said)):
            kept += segment
        at = end
    return bytes(kept) + b"\xff\xd9"


_PNG = b"\x89PNG\r\n\x1a\n"
# The picture and its colours. Everything else is about whoever made it, or unknown.
_PNG_PARTS = {
    *(b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"acTL", b"fcTL", b"fdAT", b"bKGD", b"pHYs"),
    *(b"cHRM", b"gAMA", b"iCCP", b"sRGB", b"sBIT", b"cICP", b"mDCV", b"cLLI"),
}


def _png(content: bytes) -> bytes:
    kept, at, kind = bytearray(_PNG), len(_PNG), b""
    while at + 12 <= len(content) and kind != b"IEND":
        end = at + 12 + int.from_bytes(content[at : at + 4])
        kind = content[at + 4 : at + 8]
        if kind in _PNG_PARTS:
            kept += content[at:end]
        elif kind in {b"tEXt", b"zTXt"}:
            kept += _painted(content[at + 8 : end - 4], packed=kind == b"zTXt")
        at = end
    return bytes(kept)


def _painted(text: bytes, *, packed: bool) -> bytes:
    """What says how to read the picture that someone painted on an object in Cura.

    Without it, whoever opens the project loses the supports that were painted. It is written again
    from what is understood of it, so nothing else goes through.
    """
    name, _, said = text.partition(b"\0")
    if name.decode(errors="replace") != cura_painting.NOTE:
        return b""
    if packed:
        with suppress(zlib.error):
            # After a byte for the way it is packed.
            said = zlib.decompressobj().decompress(said[1:], cura_painting.LONGEST_NOTE + 1)
    uses = cura_painting.uses(said.decode(errors="replace"))
    if not uses:
        return b""
    part = b"tEXt" + name + b"\0" + json.dumps(uses).encode()
    return struct.pack(">I", len(part) - 4) + part + struct.pack(">I", zlib.crc32(part))


_WEBP_PARTS = {b"VP8X", b"VP8 ", b"VP8L", b"ALPH", b"ANIM", b"ANMF", b"ICCP"}
# What the first part announces, and that is not there any more: EXIF and XMP.
_WEBP_NOTES = 0x08 | 0x04


def _webp(content: bytes) -> bytes:
    kept, at = bytearray(b"WEBP"), 12
    while at + 8 <= len(content):
        size = int.from_bytes(content[at + 4 : at + 8], "little")
        # Each part starts at an even place.
        end = at + 8 + size + size % 2
        if content[at : at + 4] in _WEBP_PARTS:
            kept += content[at:end]
        at = end
    if kept.startswith(b"WEBPVP8X"):
        kept[12] &= ~_WEBP_NOTES
    return b"RIFF" + struct.pack("<I", len(kept)) + kept


# Which side of a photo is up. Phones write it next to the picture, and do not turn it.
_ORIENTATION = 0x0112
_TURNED = range(2, 9)


def _turned(notes: bytes) -> bytes:
    """What a photo says about itself (EXIF), with nothing left but the side that is up."""
    order = ">" if notes.startswith(b"MM") else "<"
    with suppress(struct.error):
        (at,) = struct.unpack_from(f"{order}I", notes, 4)
        (count,) = struct.unpack_from(f"{order}H", notes, at)
        for entry in range(at + 2, at + 2 + 12 * count, 12):
            name, _kind, _length, side = struct.unpack_from(f"{order}HHIH", notes, entry)
            if name == _ORIENTATION and side in _TURNED:
                return struct.pack("<4sIHHHIHxxI", b"II*\0", 8, 1, name, 3, 1, side, 0)
    return b""


def _photo(source: Path, copy: Path) -> None:
    """A photo that was sent as a file: the same picture to the last point, and still upright."""
    content, added = source.read_bytes(), b""
    if content.startswith(b"\xff\xd8"):
        cleaned, start, picture = _jpeg(content), 2, b"\xff\xda"
        if notes := _turned(content.partition(b"Exif\0\0")[2]):
            added = b"\xff\xe1" + (len(notes) + 8).to_bytes(2) + b"Exif\0\0" + notes
    elif content.startswith(_PNG):
        # After its first part, which gives its size.
        cleaned, start, picture = _png(content), len(_PNG) + 25, b"IDAT"
        if notes := _turned(content.partition(b"eXIf")[2]):
            named = b"eXIf" + notes
            added = len(notes).to_bytes(4) + named + zlib.crc32(named).to_bytes(4)
    else:
        cleaned, start, picture = _webp(content), 0, b"VP8"
    # The first part of a large WebP has nearly the same name, and shows nothing.
    if picture not in cleaned.replace(b"VP8X", b""):
        # Something else under that name: nobody can say what it holds.
        raise ValueError("not a photo")
    copy.write_bytes(cleaned[:start] + added + cleaned[start:])


def _settings(content: bytes) -> bytes:
    if content.lstrip().startswith(b"{"):
        settings = json.loads(content)
        names = profiles.doubtful(threemf.written(content))
        kept = {key: _kept(key, value, names) for key, value in settings.items()}
        return json.dumps(kept, ensure_ascii=False, indent=4).encode()
    if content.lstrip().startswith(b";"):
        lines = content.splitlines(keepends=True)
        people = _People(lines)
        return b"".join(_line(line, people) for line in lines)
    return _FOLDERS.sub(lambda one: one[1] or one[2], content)


def _kept(key: str, value: Any, names: Names) -> Any:
    if key.lower() == _PRINTER_NOTES:
        return b"\n".join(_WORDS.findall(str(value).encode())).decode()
    if _KEY.fullmatch(key):
        return [] if isinstance(value, list) else ""
    value = _placed(value)
    named = len(key) <= LONGEST_NAME and _NAMED_KEY.fullmatch(key)
    return profiles.renamed(key, value, names) if named else value


def _placed(value: Any) -> Any:
    """A setting that is a file on a computer keeps the name of the file."""
    if isinstance(value, list):
        return [_placed(one) for one in value]
    return _PLACED.sub("", value) if isinstance(value, str) else value


def _bgcode(source: Path, copy: Path) -> None:
    """The same blocks, with their settings cleaned and their sums worked out again."""
    people = _People()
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
            if kind not in _BLOCKS or (kind in _SETTINGS and compression not in _READ):
                # Nobody can say what it holds.
                raise ValueError("written in another way")
            if kind in _SETTINGS:
                text = zlib.decompress(data) if compression else data
                lines = text.split(b"\n")
                said = _People(lines)
                data = b"\n".join(_renamed(_ini(line), said.names) for line in lines)
                compression, whole = 0, len(data)
                people = said if kind == _CHOSEN else people
            # Unpacking them takes time, and most profiles are official and have no note of a print.
            elif kind == _MOVEMENTS and (people.names or people.told.get("notes")):
                (encoding,) = struct.unpack("<H", parameters)
                text = packed.text(data, compression, encoding, whole)
                cleaned = b"".join(_line(line, people) for line in text.splitlines(keepends=True))
                if cleaned != text:
                    data, whole = packed.again(cleaned, compression), len(cleaned)
            block = struct.pack("<HHI", kind, compression, whole)
            if compression:
                block += struct.pack("<I", len(data))
            block += parameters + data
            writer.write(block)
            if checksum:
                writer.write(struct.pack("<I", zlib.crc32(block)))


_MOVEMENTS, _CHOSEN, _THUMBNAIL = 1, 2, 5
_SETTINGS = {0, _CHOSEN, 3, 4}
_BLOCKS = {*_SETTINGS, _MOVEMENTS, _THUMBNAIL}
# As they are, or as zlib packs them.
_READ = {0, 1}
_INI = re.compile(rb"^(\s*(?:" + PRIVATE.encode() + rb"|produced on)\s*=)(.*)$", re.IGNORECASE)


def _ini(line: bytes) -> bytes:
    return _PLACED_LINE.sub(rb"\1", _INI.sub(lambda one: one[1] + _words(one), line))


def _exactly(reader: BinaryIO, size: int) -> bytes:
    data = reader.read(size)
    if len(data) != size:
        raise ValueError("cut short")
    return data


# FILE_NAME holds the name of the author, their company, the date and often a folder. The rest is
# in the data of some programs. Strings may hold a parenthesis or a semicolon, and a quote is
# written twice there: for this, it is one string after another. Nothing else holds an equals sign,
# except the short comments that some programs put before each value.
_STATEMENT = rb"((?:'[^']*'|/\*(?:[^*]|\*(?!/)){0,300}+\*/|/(?!\*)|[^';=/])*)\)\s*;"
_FILE_NAME = re.compile(rb"\bFILE_NAME\s*\(" + _STATEMENT)
_PEOPLE = re.compile(
    rb"(=\s*(?:PERSON|ORGANIZATION|ADDRESS|PERSONAL_ADDRESS|ORGANIZATIONAL_ADDRESS)\s*\()"
    + _STATEMENT
)
_MOMENTS = re.compile(
    rb"(=\s*(?:CALENDAR_DATE|LOCAL_TIME|COORDINATED_UNIVERSAL_TIME_OFFSET)\s*\()" + _STATEMENT
)
_STRING = re.compile(rb"'(?:[^']|'')*'")


def _step(source: Path, copy: Path) -> None:
    """Statement by statement, whatever their length."""
    with source.open("rb") as reader, copy.open("wb") as writer:
        left = b""
        while piece := reader.read(_BLOCK):
            left += piece
            # The end of a line too: a name may hold a semicolon.
            cut = max(left.rfind(b";\n"), left.rfind(b";\r")) + 1
            writer.write(_nobody(left[:cut]))
            left = left[cut:]
        writer.write(_nobody(left))


def _nobody(statements: bytes) -> bytes:
    named = _FILE_NAME.sub(b"FILE_NAME('','1970-01-01T00:00:00',(''),(''),'','','');", statements)
    empty = _PEOPLE.sub(lambda one: one[1] + _STRING.sub(b"''", one[2]) + b");", named)
    # 1 January 1970 at midnight, in no particular part of the world.
    return _MOMENTS.sub(_long_ago, empty)


def _long_ago(statement: re.Match[bytes]) -> bytes:
    values = statement[2].split(b",")
    if b"CALENDAR_DATE" in statement[1]:
        values[:3] = [b"1970", b"1", b"1"]
    else:
        # Numbers only: what follows is a reference, or the side of the world.
        values = [re.sub(rb"^\s*\d+", b"0", value) for value in values]
        values = [re.sub(rb"^0\.\d+", b"0.", value) for value in values]
    return statement[1] + b",".join(values) + b");"


_STL_HEADER = 80
_TRIANGLE = 50
# A line of a mesh written as text: words of the format, and numbers. A normal that a program could
# not compute may be "-nan(ind)" or "1.#QNAN".
_MESH_LINE = re.compile(
    rb"""\s*+(?:(?:facet|normal|outer|loop|vertex|endloop|endfacet
        |[-+]?(?:inf|nan(?:\((?:ind|snan)\))?|1\.\#(?:inf|ind|qnan|snan)0*+)
        |[-+.0-9e]++)(?:\s++|$))*+""",
    re.IGNORECASE | re.VERBOSE,
)


def _stl(source: Path, copy: Path) -> None:
    """Only the mesh. Programs write names and folders before it, and may write anything after."""
    size = source.stat().st_size
    with source.open("rb") as reader, copy.open("wb") as writer:
        reader.seek(_STL_HEADER)
        count = int.from_bytes(reader.read(4), "little")
        if size >= _STL_HEADER + 4 + count * _TRIANGLE and count:
            writer.write(b"\0" * _STL_HEADER + count.to_bytes(4, "little"))
            left = count * _TRIANGLE
            while block := reader.read(min(left, _BLOCK)):
                writer.write(block)
                left -= len(block)
            return
        reader.seek(0)
        for line in reader:
            if named := re.match(rb"\s*(solid|endsolid)\b", line, re.IGNORECASE):
                writer.write(named[1] + b"\n")
            elif _MESH_LINE.fullmatch(line):
                writer.write(line)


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
    ".jpg": _photo,
    ".jpeg": _photo,
    ".png": _photo,
    ".webp": _photo,
}
EXTENSIONS = frozenset(_CLEANERS)

if __name__ == "__main__":
    # Little is added to a file, whatever it holds: what grows further is made to fill the disk.
    limit.apply(written=2 * Path(sys.argv[1]).stat().st_size + 16 * _BLOCK)
    _CLEANERS[sys.argv[2]](Path(sys.argv[1]), Path(sys.argv[3]))
