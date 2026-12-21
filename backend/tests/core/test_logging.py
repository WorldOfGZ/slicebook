"""Log output."""

import json
import logging

import pytest

from slicebook.core.config import get_settings
from slicebook.core.logging import configure_logging, get_logger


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


def test_the_server_access_log_is_silenced() -> None:
    """uvicorn would log client addresses and share tokens."""
    configure_logging()
    assert logging.getLogger("uvicorn.access").disabled
