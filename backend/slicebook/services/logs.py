"""The logs, for administrators: read them, clear them, and show them to someone (docs/adr/0024)."""

import os
import platform
import re
import shutil
import sqlite3
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from itertools import islice
from pathlib import Path
from typing import Any, Literal

from alembic.runtime.migration import MigrationContext
from sqlalchemy.orm import Session

from slicebook import __version__
from slicebook.core import limits, traces
from slicebook.core.config import get_settings
from slicebook.core.logging import Level, get_logger, log_file
from slicebook.models import AuditAction, User
from slicebook.services import audit, instance, integrations
from slicebook.storage import disk

# What happens in the interface, where nobody but its user would see it.
_browser = get_logger("slicebook.browser")

# GitHub refuses a message of more than 65536 characters, and people write around it.
_LONGEST_REPORT = 60_000
_ABOUT_A_LINE = {"id", "timestamp", "level", "logger", "event", "exception"}
# A frame of a script, whatever the browser writes around it.
_FRAME = re.compile(r"([\w.-]{1,80}\.(?:m?js|ts|vue)):(\d{1,7}):(\d{1,7})")
_MOST_FRAMES = 8


@dataclass(frozen=True)
class Entry:
    """A line of the logs."""

    id: str
    at: datetime
    level: Level
    source: str
    event: str
    details: dict[str, str]
    trace: str | None


def page(level: Level, before: str | None, limit: int) -> list[Entry]:
    """Lines at least as serious as ``level``, from the most recent, older than ``before``."""
    older = (one for one in _entries(level) if before is None or int(one.id) < int(before))
    return list(islice(older, limit))


def clear(db: Session, actor: User) -> None:
    """Forget every line. The activity log remembers who asked for it."""
    if file := log_file():
        with disk.reported():
            file.clear()
    audit.record(db, AuditAction.LOGS_CLEARED, actor)
    db.commit()


def report(db: Session, level: Level) -> str:
    """What someone who helps needs to know: the installation, then the lines, the last one last."""
    lines: list[str] = []
    room = _LONGEST_REPORT
    for entry in _entries(level):
        written = _written(entry)
        room -= len(written) + 1
        if room < 0:
            lines.append("(older lines are left out)")
            break
        lines.append(written)
    return "\n".join([*_installation(db), "", *reversed(lines or ["(no line)"])]) + "\n"


def told_by_a_browser(  # noqa: PLR0913 - what it says
    user: User,
    *,
    level: Literal["error", "warning"],
    name: str,
    reason: str,
    stack: str,
    page_of: str,
) -> None:
    """Something went wrong in the interface. What it quotes is left out, as everywhere."""
    limits.browsers.take(str(user.id))
    frames = [f"{file}:{line}:{column}" for file, line, column in _FRAME.findall(stack)]
    _browser.log(
        Level(level).number,
        "the interface had a problem",
        error=name,
        reason=traces.speakable(reason) or None,
        page=page_of,
        exception="\n".join(f"  {frame}" for frame in frames[:_MOST_FRAMES]) or None,
    )


def _entries(level: Level) -> Iterator[Entry]:
    file = log_file()
    for line in file.read() if file else ():
        entry = _entry(line)
        if entry.level.number >= level.number:
            yield entry


def _entry(line: dict[str, Any]) -> Entry:
    known = line["level"] in set(Level)
    details = {
        key: traces.plain(str(value))
        for key, value in line.items()
        if key not in _ABOUT_A_LINE and value is not None
    }
    return Entry(
        id=line["id"],
        at=datetime.fromisoformat(line["timestamp"]),
        # Libraries also know "critical".
        level=Level(line["level"]) if known else Level.ERROR,
        source=str(line.get("logger", "")).removeprefix("slicebook."),
        event=traces.plain(str(line["event"])),
        details=details,
        trace=line.get("exception"),
    )


def _written(entry: Entry) -> str:
    details = " ".join(f"{key}={value}" for key, value in entry.details.items())
    said = f"{entry.at:%Y-%m-%d %H:%M:%S} {entry.level.upper():7} {entry.source}: {entry.event}"
    trace = [f"    {traces.plain(line)}" for line in (entry.trace or "").splitlines()]
    return "\n".join([f"{said} {details}".rstrip(), *trace])


def _installation(db: Session) -> list[str]:
    """The versions, the room and the choices that change how the application works. Nothing else:
    neither an address, nor how much is in the library."""
    settings = get_settings()
    revision = MigrationContext.configure(db.connection()).get_current_revision()
    used = [one.manifest.id for one in integrations.overview(db) if one.enabled]
    known = sqlite3.sqlite_version
    return [
        f"Slicebook {__version__}, database {revision}",
        f"{platform.platform()}, Python {platform.python_version()}, SQLite {known}",
        *([f"Runs as {os.getuid()}:{os.getgid()}"] if sys.platform != "win32" else []),
        f"Free: {_free(settings.data_dir)} for data, {_free(settings.library_dir)} for library",
        f"Integrations: {', '.join(used) or 'none'}",
        f"Level: {instance.read(db).log_level}. Times are in UTC.",
    ]


def _free(folder: Path) -> str:
    try:
        return f"{shutil.disk_usage(folder).free / 1e9:.1f} GB"
    except OSError:
        return "unknown"
