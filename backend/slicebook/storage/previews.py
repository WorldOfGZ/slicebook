"""Small copies of the photos, in /data. Made again when they are missing."""

import uuid
from pathlib import Path

from slicebook.core.config import get_settings
from slicebook.storage import disk


def path(photo_id: uuid.UUID) -> Path:
    """Where the small copy of a photo is, or would be."""
    return get_settings().previews_dir / f"{photo_id.hex}.jpg"


def forget(photo_id: uuid.UUID) -> None:
    """Delete the small copy of a photo."""
    with disk.reported():
        path(photo_id).unlink(missing_ok=True)
