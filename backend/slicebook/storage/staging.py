"""Files being sent, in /data until they are complete. The library only ever sees whole files."""

import time
import uuid
from datetime import timedelta
from pathlib import Path

from slicebook.core.config import get_settings
from slicebook.storage import disk, locks

# How long an upload that stopped can still go on.
LIFETIME = timedelta(days=1)


def path(key: uuid.UUID) -> Path:
    """Where the bytes of an upload are."""
    return get_settings().uploads_dir / key.hex


def start(key: uuid.UUID, size: int) -> None:
    """Make an empty file, if ``size`` bytes can follow."""
    settings = get_settings()
    with disk.reported():
        settings.uploads_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        # On a single disk it is there twice for a moment: sent, then copied to its project.
        same = settings.uploads_dir.stat().st_dev == settings.library_dir.stat().st_dev
        disk.check_room(settings.uploads_dir, 2 * size if same else size)
        disk.check_room(settings.library_dir, size)
        path(key).touch(mode=0o600, exist_ok=False)


def received(key: uuid.UUID) -> int:
    """How much of an upload is here."""
    with disk.reported():
        return path(key).stat().st_size


def append(key: uuid.UUID, piece: bytes) -> None:
    """Add a piece at the end, if the disk still has room for it.

    What other uploads announced is not kept for them: anyone could then announce the whole disk
    and send nothing.
    """
    with locks.held(locks.PIECES), disk.reported():
        disk.check_room(get_settings().uploads_dir, len(piece))
        with path(key).open("ab") as file:
            file.write(piece)


def delete(key: uuid.UUID) -> None:
    """Forget an upload."""
    with disk.reported():
        path(key).unlink(missing_ok=True)


def exists(key: uuid.UUID) -> bool:
    """Whether an upload can go on."""
    return path(key).exists()


def purge() -> None:
    """Delete the files that stopped growing long ago."""
    oldest = time.time() - LIFETIME.total_seconds()
    folder = get_settings().uploads_dir
    if not folder.is_dir():
        return
    with disk.reported():
        for file in folder.iterdir():
            if file.stat().st_mtime < oldest:
                file.unlink(missing_ok=True)
