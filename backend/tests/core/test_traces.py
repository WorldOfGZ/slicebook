"""What an error says in the logs: where, and never about what."""

import sqlite3
import subprocess
import sys
from contextlib import closing

import pytest

from slicebook.core import traces
from slicebook.core.errors import AppError, ErrorCode

GIFT = "/library/a gift for someone.stl"


def _raised(exc: Exception, cause: Exception | None = None) -> Exception:
    try:
        raise exc from cause
    except Exception as caught:
        return caught


def test_the_way_through_the_program_is_there_and_the_message_is_not() -> None:
    """The name of a file is in the message of most errors of a disk."""
    told = traces.explain(_raised(ValueError(GIFT), _raised(PermissionError(13, "no", GIFT))))
    lines = told.splitlines()
    assert lines[0] == "ValueError"
    assert lines[2] == "PermissionError: EACCES"
    # Neither the folder of the developer nor the one of someone.
    assert lines[1].startswith("  tests/core/test_traces.py:")
    assert lines[1].endswith(" in _raised")
    assert "gift" not in told


def test_each_error_gives_its_code() -> None:
    """It is what one looks for on the Internet."""
    with closing(sqlite3.connect(":memory:")) as opened, pytest.raises(sqlite3.Error) as database:
        opened.execute("SELECT 'a gift' FROM nowhere")
    with pytest.raises(subprocess.CalledProcessError) as process:
        subprocess.run([sys.executable, "-c", "raise SystemExit(3)"], check=True)
    app = AppError(ErrorCode.DISK_FULL, GIFT, 507)
    given = [database.value, process.value, app, OSError("no number"), KeyError(GIFT)]
    assert [traces.explain(one).splitlines()[0] for one in given] == [
        "OperationalError: SQLITE_ERROR",
        "CalledProcessError: exit code 3",
        "AppError: disk_full",
        "OSError",
        "KeyError",
    ]


def test_a_mistake_of_the_program_keeps_its_message() -> None:
    """It speaks of variables, and nothing else would tell what is wrong."""
    told = traces.explain(_raised(AttributeError("'NoneType' object has no attribute 'size'")))
    assert told.startswith("AttributeError: 'NoneType' object has no attribute 'size'")


def test_several_errors_at_once() -> None:
    """Those of a group, those that led to others, and never in circles."""
    group = ExceptionGroup("several", [_raised(KeyError(1)), _raised(IndexError(2))])
    heads = [line for line in traces.explain(group).splitlines() if not line.startswith(" ")]
    assert heads == ["ExceptionGroup", "KeyError", "IndexError"]
    one, other = ValueError(), TypeError()
    one.__cause__, other.__cause__ = other, one
    assert traces.explain(one).splitlines() == ["ValueError", "TypeError"]


def test_an_error_says_which_part_of_the_application_it_went_through() -> None:
    """One place is enough when the kind of error says the rest."""
    assert traces.origin(_raised(ValueError())) is None
    with pytest.raises(AttributeError) as inside:
        traces.explain(None)  # pyright: ignore[reportArgumentType]
    place = traces.origin(inside.value)
    assert place is not None
    assert place.startswith("slicebook/core/traces.py:")


@pytest.mark.parametrize(
    ("said", "kept"),
    [
        ("Cannot read properties of undefined (reading 'x')", None),
        ("Can't find variable: size", None),
        ("Unexpected token 'S', \"Secret gift\" is not valid JSON", "Unexpected token 'S', [text]"),
        ("Failed to fetch https://prints.example.com/s/abc?key=1", "Failed to fetch [address]"),
        ("blob:http://192.0.2.1/7f is gone", "[address] is gone"),
        ("no 'a gift for Bob' here", "no [text] here"),
        ('cut in the middle of "a gift', "cut in the middle of [text]"),
        ("two\nlines and ```code", "two lines and    code"),
    ],
)
def test_messages_lose_what_they_quote(said: str, kept: str | None) -> None:
    """Names of variables stay: they are single words."""
    assert traces.speakable(said).startswith(kept or said)
    assert "gift" not in traces.speakable(said)


def test_a_message_has_an_end() -> None:
    """Whatever someone sends."""
    assert len(traces.speakable("a b " * 10_000)) <= 200
