"""What someone paints on an object in Cura: a picture that goes around the shape.

Each point of it has a few bits for the supports, a few for the seam and a few for the extruder. A
text inside the picture says which. The names come from cura/Scene/SliceableObjectDecorator.py and
from plugins/PaintTool/PaintView.py.
"""

import hashlib
import io
import json
import zlib
from collections.abc import Mapping
from zipfile import BadZipFile, ZipFile

from PIL import Image

from slicebook.metadata import cura
from slicebook.metadata.painting import HELD, REFUSED, WANTED, Paint

# Where the picture says what its bits are for.
NOTE = "Description"
# As {"support": [0, 1], "seam": [2, 3], "extruder": [4, 7]}. It is never as long as this.
LONGEST_NOTE = 200

_USES = ("support", "seam", "extruder")
# The last bit of a point, which has three colours of eight bits each: blue has the first ones.
_LAST_BIT = 23
_COLOURS = "BGR"
# Cura makes no picture with a longer side, and few that are smaller, even for a small object.
# In points, for one of them then for a whole project.
_LARGEST = 4096 * 4096
_MOST = 32 * _LARGEST
# In bytes, once it is packed.
_HEAVIEST = 32 * 1024 * 1024


def uses(note: str) -> dict[str, tuple[int, int]]:
    """The first and the last bit of each use. Nothing for a picture that is something else."""
    if len(note) > LONGEST_NOTE:
        return {}
    try:
        told = json.loads(note)
    except ValueError:
        return {}
    found: dict[str, tuple[int, int]] = {}
    for use in _USES if isinstance(told, dict) else ():
        match told.get(use):
            case [int(first), int(last)] if 0 <= first <= last <= _LAST_BIT:
                found[use] = int(first), int(last)
            case _:
                pass
    return found


def read(archive: ZipFile, pictures: Mapping[str, str]) -> dict[str, Paint] | None:
    """What is painted on each object, from the name of its picture.

    Nothing at all when one of them cannot be read: what is left out would look absent.
    """
    left = _MOST
    known: dict[tuple[int, int], Paint] = {}
    found: dict[str, Paint] = {}
    for number, name in pictures.items():
        try:
            # The copies of an object have the same picture, each under a name of its own.
            entry = archive.getinfo(name)
            same = entry.CRC, entry.file_size
            if same in known:
                found[number] = known[same]
                continue
            content = cura.take(archive, name, _HEAVIEST)
            with Image.open(io.BytesIO(content), formats=("PNG",)) as picture:
                left -= picture.width * picture.height
                if left < 0:
                    return None
                found[number] = known[same] = _of(picture)
        except (
            *(BadZipFile, EOFError, KeyError, OSError, SyntaxError, ValueError, zlib.error),
            Image.DecompressionBombError,
        ):
            return None
    return found


def _of(picture: Image.Image) -> Paint:
    paint = Paint()
    about = uses(str(picture.info.get(NOTE, "")))
    if not about:
        # An object can come with a picture of its own, which is no paint.
        return paint
    if picture.width * picture.height > _LARGEST:
        raise ValueError("larger than what Cura makes")
    for use, (first, last) in about.items():
        if first // 8 != last // 8:
            raise ValueError("written in another way")
        most = (1 << (last - first + 1)) - 1
        asked = [(point >> first % 8) & most for point in range(256)]
        points = picture.getchannel(_COLOURS[first // 8]).point(asked)
        found = {value for value, count in enumerate(points.histogram()) if count}
        if use == "extruder":
            # Cura counts those that print from 0, and all the points of the picture.
            paint.filaments = found
            continue
        for how in found & {WANTED, REFUSED}:
            # Unlike the others, it prints the supports that are painted even when they are off.
            what = "seam" if use == "seam" else HELD if how == WANTED else "supports"
            paint.marks[what, how] = _mark(points, how)
    return paint


def _mark(points: Image.Image, how: int) -> str:
    """Not the same once it is painted in another way, and whatever else is painted there."""
    alone = points.point([value == how for value in range(256)])
    size = f"{alone.width}x{alone.height}:".encode()
    return hashlib.blake2b(size + alone.tobytes(), digest_size=8).hexdigest()
