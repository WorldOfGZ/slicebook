"""Centralized logging: use ``get_logger(__name__)`` everywhere, never ``logging`` directly.

Everything goes to the standard output, which the container runtime collects, and to a small file
that administrators read in the interface (core/logfile.py). Never log passwords, tokens, file
names, note contents or IP addresses (docs/PRIVACY.md): both are made to be shown to others.
"""

import logging
import sys
from enum import StrEnum
from typing import Any

import structlog
from structlog.types import Processor

from slicebook.core.config import get_settings
from slicebook.core.logfile import LogFile
from slicebook.core.traces import formatted


class Level(StrEnum):
    """How much is written: what a level says, and what the ones before it say."""

    # Something did not work.
    ERROR = "error"
    # Something else went on without what it lacked.
    WARNING = "warning"
    # What was changed, and what was refused.
    INFO = "info"
    # Every request, and what each part of the application did.
    DEBUG = "debug"

    @property
    def number(self) -> int:
        """The same for the standard library."""
        return logging.getLevelNamesMapping()[self.name]


_SHARED: list[Processor] = [
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.add_log_level,
    structlog.stdlib.add_logger_name,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    structlog.processors.ExceptionRenderer(formatted),
]


class _Outputs:
    """The ones in use. They follow the settings, which tests change."""

    file: LogFile | None = None
    all: tuple[logging.Handler, ...] = ()


def _told_already(record: logging.LogRecord) -> bool:
    """Leave out what the server repeats: the whole message of an error, file names included.

    The application logs the same ones without it (api/errors.py and main.py).
    """
    return not record.getMessage().startswith(("Exception in ASGI application", "Traceback "))


def _worth_reading(record: logging.LogRecord) -> bool:
    """Of what migrations say at every start, only the changes of the database."""
    return record.levelno > logging.INFO or record.getMessage().startswith("Running")


def _for_the_console_only(_logger: Any, _method: str, event: Any) -> Any:
    """The setup code is for whoever reads the logs of the container, and for nobody else."""
    return {key: value for key, value in event.items() if key != "setup_code"}


def _handler(handler: logging.Handler, *processors: Processor) -> logging.Handler:
    clean = structlog.stdlib.ProcessorFormatter.remove_processors_meta
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=_SHARED, processors=[clean, *processors]
        )
    )
    return handler


def configure_logging() -> None:
    """Route structlog and standard library records to the console and to the file."""
    settings = get_settings()
    json_lines = structlog.processors.JSONRenderer()
    plain_text = structlog.dev.ConsoleRenderer(colors=False)
    file = _Outputs.file = LogFile(settings.data_dir / "logs")
    _Outputs.all = (
        _handler(
            logging.StreamHandler(sys.stdout),
            json_lines if settings.env == "production" else plain_text,
        ),
        _handler(file, _for_the_console_only, file.number, json_lines),
    )
    logging.getLogger().handlers = list(_Outputs.all)
    set_level(Level.INFO)
    # uvicorn's own access log would write client addresses and share tokens: the request log
    # in slicebook.core.http replaces it.
    logging.getLogger("uvicorn.access").disabled = True
    # httpx2 would write every address that integrations ask, with the names of files on printers.
    logging.getLogger("httpx2").disabled = True
    logging.getLogger("uvicorn.error").filters = [_told_already]
    logging.getLogger("alembic.runtime.migration").filters = [_worth_reading]
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *_SHARED,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
    )


def log_apart() -> None:
    """For a command: its output is its answer, which a script reads."""
    structlog.configure(logger_factory=structlog.PrintLoggerFactory(sys.stderr))


def set_level(level: Level) -> None:
    """Choose how much is written, at once."""
    logging.getLogger("slicebook").setLevel(level.number)
    # The details of the libraries are full of names, addresses and requests to the database.
    logging.getLogger().setLevel(max(level.number, Level.INFO.number))
    # Some libraries choose a level of their own.
    for output in _Outputs.all:
        output.setLevel(level.number)


def log_file() -> LogFile | None:
    """What administrators read, once the application has started."""
    return _Outputs.file


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a logger for ``name`` (pass ``__name__``)."""
    return structlog.stdlib.get_logger(name)
