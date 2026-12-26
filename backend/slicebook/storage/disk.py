"""Failures of a disk, told in a way that people can act on."""

import errno
import os
import shutil
import stat
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from slicebook.core import traces
from slicebook.core.errors import AppError, ErrorCode
from slicebook.core.logging import get_logger

logger = get_logger(__name__)

_FULL = {errno.ENOSPC, errno.EDQUOT}
# Kept free, so that the database can still write.
_RESERVE = 100 * 1024 * 1024
# A tenth of a small disk, and this much of a large one, is when people are told.
_LOW = 5 * 10**9


@dataclass(frozen=True)
class Room:
    """What is left on a disk, in bytes."""

    free: int
    total: int
    # The same for two folders of one disk.
    device: int

    @property
    def low(self) -> bool:
        """Whether it is nearly full."""
        return self.free < min(self.total / 10, _LOW)


@contextmanager
def reported() -> Iterator[None]:
    """Turn a failure of the disk into an error of the application."""
    try:
        yield
    except OSError as exc:
        # Without the path, which holds the name of a file.
        logger.error(
            "the disk failed",
            error=errno.errorcode.get(exc.errno or 0, type(exc).__name__),
            where=traces.origin(exc),
        )
        if exc.errno in _FULL:
            raise _full() from exc
        raise AppError(
            ErrorCode.LIBRARY_UNAVAILABLE, "The files cannot be read or written", 503
        ) from exc


def check_room(folder: Path, size: int) -> None:
    """Refuse a file that would fill the disk, before it is sent rather than after."""
    with reported():
        if shutil.disk_usage(folder).free < size + _RESERVE:
            raise _full()


def room(folder: Path) -> Room | None:
    """What is left on the disk of a folder, unless it does not answer."""
    try:
        found = shutil.disk_usage(folder)
        return Room(found.free, found.total, folder.stat().st_dev)
    except OSError:
        return None


def used(path: str | os.PathLike[str]) -> int:
    """What a file or a folder takes, in bytes. For /data only: a network share would take long."""
    total = 0
    # Files come and go while they are counted, and a disk may have folders of its own.
    with suppress(OSError):
        found = os.lstat(path)
        if not stat.S_ISDIR(found.st_mode):
            return found.st_size
        with os.scandir(path) as inside:
            for one in inside:
                total += used(one)
    return total


def settle(writer: BinaryIO) -> None:
    """Make sure that the content is on the disk, and not only on its way."""
    writer.flush()
    os.fsync(writer.fileno())


def _full() -> AppError:
    return AppError(ErrorCode.DISK_FULL, "Not enough room on the disk", 507)
