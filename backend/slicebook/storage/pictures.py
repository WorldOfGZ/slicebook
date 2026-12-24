"""Pictures and light copies of versions, in /data: made by a browser, or found in a sliced file."""

import re
import shutil
import uuid
from pathlib import Path

from slicebook.core.config import get_settings
from slicebook.storage import disk

# The number changes when metadata/clean.py removes more: a copy made before is not given any more.
_PUBLIC = "public-4"
_HEX = re.compile(r"[0-9a-f]{32}")


def folder(version_id: uuid.UUID) -> Path:
    """Where the pictures of a version are, or would be."""
    return get_settings().pictures_dir / version_id.hex


def drawn(version_id: uuid.UUID) -> Path:
    """The object, drawn by a browser."""
    return folder(version_id) / "object.webp"


def plate(version_id: uuid.UUID, number: int) -> Path:
    """A plate, drawn by the slicer."""
    return folder(version_id) / f"plate_{number}.webp"


def photo(version_id: uuid.UUID, number: int) -> Path:
    """A photo that the author of a model put in the file."""
    return folder(version_id) / f"photo_{number}.jpg"


def light(version_id: uuid.UUID, number: int) -> Path:
    """The light copy of a plate, or of the whole object with 0 (metadata/light.py)."""
    return folder(version_id) / f"light_{number}.bin"


def lights(version_id: uuid.UUID) -> list[int]:
    """The plates that have a light copy."""
    found = folder(version_id).glob("light_*.bin")
    return sorted(int(path.stem.removeprefix("light_")) for path in found)


def public(version_id: uuid.UUID) -> Path:
    """The copy without personal data that public links give (services/shares.py)."""
    return folder(version_id) / _PUBLIC


def kept() -> set[uuid.UUID]:
    """Every version that has something here."""
    root = get_settings().pictures_dir
    if not root.is_dir():
        return set()
    return {uuid.UUID(path.name) for path in root.iterdir() if _HEX.fullmatch(path.name)}


def prepare(version_id: uuid.UUID) -> Path:
    """Make the folder of a version."""
    path = folder(version_id)
    with disk.reported():
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def forget(version_id: uuid.UUID) -> None:
    """Delete the pictures of a version."""
    shutil.rmtree(folder(version_id), ignore_errors=True)


def all_public() -> list[Path]:
    """Every copy made for public links, those that an older version made included."""
    root = get_settings().pictures_dir
    return list(root.glob("*/public*")) if root.is_dir() else []
