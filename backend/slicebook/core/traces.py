"""What an error can say about the program without saying what it was about.

The message of an exception may hold the name of a file, an address, or what someone typed. Logs are
made to be shown to others, so they keep its type, its code and its way through the program, and
the message only when it can speak of nothing but the program (docs/adr/0024).
"""

import errno
import re
import sqlite3
import subprocess
from collections.abc import Iterator
from pathlib import Path
from traceback import FrameSummary, extract_tb
from typing import Any

from alembic.util.exc import CommandError

from slicebook.core.errors import AppError

_ROOT = Path(__file__).resolve().parents[2].as_posix()
_PACKAGES = "/site-packages/"
# Their messages name variables, types and revisions.
_ABOUT_THE_PROGRAM = (AttributeError, CommandError, ImportError, NameError, TypeError)
_MOST_ERRORS = 5
_MOST_FRAMES = 12
_LONGEST = 200

_ADDRESS = re.compile(r"\b[a-z][a-z0-9+.-]*:(?://)?[^\s'\"]*[^\s'\".,;:)]", re.IGNORECASE)
_QUOTED = re.compile(r"\"[^\"]*\"?")
# Not the one of "can't", and not a single word, which is a name of the program.
_SENTENCE = re.compile(r"(?<!\w)'(?![\w$]{1,40}')[^']*'?")
# Break lines or a frame of code, for whoever reads or pastes the text.
_UNSAFE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029`]")


def speakable(text: str, longest: int = _LONGEST) -> str:
    """A message without what it quotes, but for the names of the program, nor any address."""
    text = _ADDRESS.sub("[address]", text[: longest * 5])
    text = _SENTENCE.sub("[text]", _QUOTED.sub("[text]", text))
    return plain(text, longest)


def plain(text: str, longest: int = _LONGEST) -> str:
    """On one line, and not longer than that."""
    return _UNSAFE.sub(" ", text)[:longest].strip()


def explain(exc: BaseException) -> str:
    """The trace of an error and of those that led to it, the last one first."""
    return "\n".join(line for one in _with_causes(exc) for line in (_headline(one), *_frames(one)))


def origin(exc: BaseException) -> str | None:
    """The last place of this application that an error went through."""
    ours = [
        frame for frame in extract_tb(exc.__traceback__) if _short(frame).startswith("slicebook/")
    ]
    return _place(ours[-1]) if ours else None


def formatted(exc_info: Any) -> str:
    """The same as ``explain``, for structlog."""
    return explain(exc_info[1])


def _with_causes(exc: BaseException) -> Iterator[BaseException]:
    waiting: list[BaseException] = [exc]
    seen: set[int] = set()
    while waiting and len(seen) < _MOST_ERRORS:
        one = waiting.pop(0)
        if id(one) in seen:
            continue
        seen.add(id(one))
        yield one
        if isinstance(one, BaseExceptionGroup):
            waiting += one.exceptions
        cause = one.__cause__ or (None if one.__suppress_context__ else one.__context__)
        if cause:
            waiting.append(cause)


def _headline(exc: BaseException) -> str:
    said = _reason(exc)
    return f"{type(exc).__name__}: {said}" if said else type(exc).__name__


def _reason(exc: BaseException) -> str | None:
    match exc:
        case AppError():
            return exc.code
        case OSError():
            return errno.errorcode.get(exc.errno or 0)
        case sqlite3.Error():
            return getattr(exc, "sqlite_errorname", None)
        case subprocess.CalledProcessError():
            return f"exit code {exc.returncode}"
        case _ if isinstance(exc, _ABOUT_THE_PROGRAM):
            return speakable(str(exc))
    return None


def _frames(exc: BaseException) -> list[str]:
    return [f"  {_place(frame)}" for frame in extract_tb(exc.__traceback__)[-_MOST_FRAMES:]]


def _place(frame: FrameSummary) -> str:
    return f"{_short(frame)}:{frame.lineno} in {frame.name}"


def _short(frame: FrameSummary) -> str:
    """Where a file is in the program, and not on the disk of someone."""
    path = Path(frame.filename).as_posix()
    if _PACKAGES in path:
        return path.rpartition(_PACKAGES)[2]
    if path.startswith(f"{_ROOT}/"):
        return path.removeprefix(f"{_ROOT}/")
    return f"python/{path.rpartition('/')[2]}"
