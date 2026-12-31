"""Read one file, in a process of its own (services/analysis.py).

Files come from anywhere. If one of them is made to exhaust a parser, it takes this process down
and nothing else.

    python -m slicebook.metadata <file> <extension> <folder for the pictures>
"""

import io
import sys
import time
from contextlib import suppress
from pathlib import Path

from PIL import Image

from slicebook.metadata import bgcode, freecad, gcode, limit, pixels, solidworks, threemf, ufp
from slicebook.metadata.details import MOST_PHOTOS

# In pixels, for the longest side.
_LARGEST = 800
# A slicer leaves a small picture in a G-code. Further than that, it would only be blurred.
_ENLARGED = 3
_MAX_PIXELS = 16_000_000
_LARGEST_PHOTO = (1600, 1600)
# In seconds. What the file says of the print matters more than its last photos.
_PATIENCE = 20
_READERS = {
    ".3mf": threemf.read,
    ".gcode.3mf": threemf.read,
    ".gcode": gcode.read,
    ".gco": gcode.read,
    ".bgcode": bgcode.read,
    ".ufp": ufp.read,
    ".sldprt": solidworks.read,
    ".sldasm": solidworks.read,
    ".slddrw": solidworks.read,
    ".fcstd": freecad.read,
}
EXTENSIONS = frozenset(_READERS)


def _save(content: bytes, path: Path) -> bool:
    """Write the pixels of a picture again, and nothing else of it.

    Slicers draw the whole plate, with nothing around a small object: only what was drawn is kept.
    """
    try:
        with Image.open(io.BytesIO(content), formats=("PNG", "JPEG", "QOI")) as sent:
            if sent.width * sent.height > _MAX_PIXELS:
                return False
            whole = sent.convert("RGBA")
            drawn = whole.crop(whole.getchannel("A").getbbox())
            scale = min(_ENLARGED, _LARGEST / max(drawn.size))
            size = (max(1, round(drawn.width * scale)), max(1, round(drawn.height * scale)))
            picture = Image.new("RGBA", size)
            picture.paste(drawn.resize(size, Image.Resampling.LANCZOS))
        picture.save(path, "WEBP", quality=85)
    except OSError, SyntaxError, ValueError:
        return False
    return True


def _keep_photos(source: Path, folder: Path) -> int:
    """The photos that come with a model, from their pixels alone. Returns how many there are."""
    kept, started = 0, time.monotonic()
    for content in threemf.photos(source):
        if kept == MOST_PHOTOS or time.monotonic() - started > _PATIENCE:
            break
        with suppress(MemoryError, OSError, SyntaxError, ValueError):
            pixels.photo(io.BytesIO(content), folder / f"photo_{kept + 1}.jpg", _LARGEST_PHOTO)
            kept += 1
    return kept


def main(source: Path, extension: str, folder: Path) -> str:
    """Return the details as JSON, and leave the pictures in ``folder``."""
    details, pictures = _READERS[extension](source)
    for plate in details.plates:
        content = pictures.get(plate.number)
        plate.picture = content is not None and _save(
            content, folder / f"plate_{plate.number}.webp"
        )
    if _READERS[extension] is threemf.read:
        details.photos = _keep_photos(source, folder)
    return details.model_dump_json()


if __name__ == "__main__":
    limit.apply()
    limit.answer(main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])))
