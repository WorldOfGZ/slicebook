"""Read one file, in a process of its own (services/analysis.py).

Files come from anywhere. If one of them is made to exhaust a parser, it takes this process down
and nothing else.

    python -m slicebook.metadata <file> <extension> <folder for the pictures>
"""

import io
import sys
from pathlib import Path

from PIL import Image

from slicebook.metadata import bgcode, gcode, threemf

_MEMORY = 1024 * 1024 * 1024
_SECONDS = 60
_LARGEST = (800, 800)
_MAX_PIXELS = 16_000_000
_READERS = {
    ".3mf": threemf.read,
    ".gcode.3mf": threemf.read,
    ".gcode": gcode.read,
    ".gco": gcode.read,
    ".bgcode": bgcode.read,
}
EXTENSIONS = frozenset(_READERS)


def _limit() -> None:
    """Where the system allows it: not on Windows, used for development only."""
    if sys.platform != "win32":
        import resource  # noqa: PLC0415 - does not exist everywhere

        resource.setrlimit(resource.RLIMIT_AS, (_MEMORY, _MEMORY))
        resource.setrlimit(resource.RLIMIT_CPU, (_SECONDS, _SECONDS))


def _save(content: bytes, path: Path) -> bool:
    """Write the pixels of a picture again, and nothing else of it."""
    try:
        with Image.open(io.BytesIO(content), formats=("PNG", "JPEG", "QOI")) as sent:
            if sent.width * sent.height > _MAX_PIXELS:
                return False
            sent.thumbnail(_LARGEST)
            picture = Image.new("RGBA", sent.size)
            picture.paste(sent.convert("RGBA"))
        picture.save(path, "WEBP", quality=85)
    except OSError, SyntaxError, ValueError:
        return False
    return True


def main(source: Path, extension: str, folder: Path) -> str:
    """Return the details as JSON, and leave the pictures of the plates in ``folder``."""
    details, pictures = _READERS[extension](source)
    for plate in details.plates:
        content = pictures.get(plate.number)
        plate.picture = content is not None and _save(
            content, folder / f"plate_{plate.number}.webp"
        )
    return details.model_dump_json()


if __name__ == "__main__":
    _limit()
    sys.stdout.write(main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])))
