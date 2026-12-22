"""Pictures of versions, in /data: drawn by a browser, or found in a sliced file."""

import shutil
import uuid
from pathlib import Path

from slicebook.core.config import get_settings
from slicebook.storage import disk


def folder(version_id: uuid.UUID) -> Path:
    """Where the pictures of a version are, or would be."""
    return get_settings().pictures_dir / version_id.hex


def drawn(version_id: uuid.UUID) -> Path:
    """The object, drawn by a browser."""
    return folder(version_id) / "object.webp"


def plate(version_id: uuid.UUID, number: int) -> Path:
    """A plate, drawn by the slicer."""
    return folder(version_id) / f"plate_{number}.webp"


def public(version_id: uuid.UUID) -> Path:
    """The copy without personal data that public links give (services/shares.py)."""
    return folder(version_id) / "public"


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
    """Every copy made for public links."""
    root = get_settings().pictures_dir
    return list(root.glob("*/public")) if root.is_dir() else []
