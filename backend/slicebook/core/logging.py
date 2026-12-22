"""Centralized logging: use ``get_logger(__name__)`` everywhere, never ``logging`` directly.

Everything goes to standard output, which the container runtime collects. Never log passwords,
tokens, file names, note contents or IP addresses (docs/PRIVACY.md).
"""

import logging
import sys

import structlog
from structlog.types import Processor

from slicebook.core.config import get_settings

_SHARED: list[Processor] = [
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.add_log_level,
    structlog.stdlib.add_logger_name,
    structlog.processors.TimeStamper(fmt="iso", utc=False),
    structlog.processors.format_exc_info,
]


def configure_logging() -> None:
    """Route structlog and standard library records to one console handler."""
    renderer: Processor = (
        structlog.processors.JSONRenderer()
        if get_settings().env == "production"
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=_SHARED,
            processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, renderer],
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    # uvicorn's own access log would write client addresses and share tokens: the request log
    # in slicebook.core.http replaces it.
    logging.getLogger("uvicorn.access").disabled = True
    # httpx2 would write every address that integrations ask, with the names of files on printers.
    logging.getLogger("httpx2").disabled = True
    structlog.configure(
        processors=[*_SHARED, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a logger for ``name`` (pass ``__name__``)."""
    return structlog.stdlib.get_logger(name)
