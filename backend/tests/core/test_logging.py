"""Log output."""

import json
import logging

import pytest
from fastapi.testclient import TestClient
from integrations.spoolman import fake_spoolman

from slicebook import main
from slicebook.core.config import get_settings
from slicebook.core.logging import Level, configure_logging, get_logger, log_file, set_level
from slicebook.integrations.outgoing import Outgoing


def _in_the_file() -> list[str]:
    file = log_file()
    assert file is not None
    return [line["event"] for line in reversed(list(file.read()))]


def test_production_logs_are_json_lines(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """One JSON object per line, for application and library records alike."""
    monkeypatch.setenv("SLICEBOOK_ENV", "production")
    get_settings.cache_clear()
    configure_logging()
    get_logger("slicebook.test").info("saved", count=3)
    logging.getLogger("library").warning("careful")
    first, second = (json.loads(line) for line in capsys.readouterr().out.splitlines())
    assert first["event"] == "saved"
    assert first["count"] == 3
    assert second["event"] == "careful"
    assert second["level"] == "warning"
    # In UTC, and saying so.
    assert first["timestamp"].endswith("Z")
    assert _in_the_file() == ["saved", "careful"]


@pytest.mark.parametrize(
    ("level", "ours", "theirs"),
    [
        (Level.ERROR, ["error"], ["error"]),
        (Level.WARNING, ["warning", "error"], ["warning", "error"]),
        (Level.INFO, ["info", "warning", "error"], ["info", "warning", "error"]),
        (Level.DEBUG, ["debug", "info", "warning", "error"], ["info", "warning", "error"]),
    ],
)
def test_a_level_says_what_the_ones_before_it_say(
    level: Level, ours: list[str], theirs: list[str]
) -> None:
    """Never the details of the libraries, which are full of names and addresses."""
    configure_logging()
    set_level(level)
    logging.getLogger("library").setLevel(logging.INFO)
    for name in ("slicebook.test", "library"):
        logger = get_logger(name)
        for one in ("debug", "info", "warning", "error"):
            getattr(logger, one)(f"{name} {one}")
    assert _in_the_file() == [
        *(f"slicebook.test {one}" for one in ours),
        *(f"library {one}" for one in theirs),
    ]


@pytest.mark.usefixtures("client")
def test_the_setup_code_is_only_for_the_container() -> None:
    """The file is made to be shown, and the code opens an instance that nobody owns yet."""
    code = get_settings().setup_code_path.read_text(encoding="ascii")
    file = log_file()
    assert file is not None
    (line,) = [one for one in file.read() if one["event"].startswith("no account yet")]
    assert "setup_code" not in line
    assert code not in str(list(file.read()))


def test_a_start_that_fails_leaves_its_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    """The container starts again and again: the next start that works shows why."""

    def broken() -> None:
        raise PermissionError(13, "Permission denied", "/library/a gift for someone.stl")

    monkeypatch.setattr(main, "upgrade_database", broken)
    with pytest.raises(PermissionError), TestClient(main.create_app()):
        pass
    file = log_file()
    assert file is not None
    (line,) = file.read()
    assert (line["event"], line["error"], line["level"]) == (
        "cannot start",
        "PermissionError",
        "error",
    )
    assert "PermissionError: EACCES" in line["exception"]
    assert "gift" not in str(line)


def test_what_the_server_repeats_is_left_out(capsys: pytest.CaptureFixture[str]) -> None:
    """It writes the whole message of an error, with the names that it holds."""
    configure_logging()
    server = logging.getLogger("uvicorn.error")
    server.error("Exception in ASGI application\n", exc_info=ValueError("a gift"))
    server.error("Traceback (most recent call last):\n  a gift")
    server.info("Application startup complete.")
    migrations = logging.getLogger("alembic.runtime.migration")
    migrations.info("Context impl %s.", "SQLiteImpl")
    migrations.info("Running %s", "upgrade 0014 -> 0015")
    assert _in_the_file() == ["Application startup complete.", "Running upgrade 0014 -> 0015"]
    assert "gift" not in capsys.readouterr().out


def test_the_server_access_log_is_silenced() -> None:
    """uvicorn would log client addresses and share tokens."""
    configure_logging()
    assert logging.getLogger("uvicorn.access").disabled


def test_what_integrations_ask_is_not_written(capsys: pytest.CaptureFixture[str]) -> None:
    """Neither the address of a machine at home, nor the name of a file on a printer."""
    configure_logging()
    with fake_spoolman() as spoolman:
        Outgoing(spoolman.address).get("/api/v1/info", {"file": "secret-gift.gcode"})
        assert spoolman.asked == [("GET", "/api/v1/info", None)]
    assert capsys.readouterr().out == ""
