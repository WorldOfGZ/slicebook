"""Open a file in a process of its own: one made to do harm only takes that process down."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from slicebook.core.logging import get_logger
from slicebook.metadata.limit import ANSWER

logger = get_logger(__name__)


class Failed(Exception):
    """The process did not do its work. Why does not matter: the file may be a trap."""


def run(module: str, *arguments: str, seconds: int, kind: str = "") -> bytes:
    """Run a module of the application, and return what it prints.

    The logs say how it went and with which kind of file, and never its name.
    """
    started = time.monotonic()
    root = str(Path(__file__).resolve().parents[2])
    # Nothing about the instance. Windows cannot start Python without SYSTEMROOT.
    system = {name: os.environ[name] for name in ("SYSTEMROOT",) if name in os.environ}
    environment = {"PYTHONPATH": root, "PYTHONDONTWRITEBYTECODE": "1", **system}
    task = module.removeprefix(".") or "details"
    command = [sys.executable, "-m", f"slicebook.metadata{module}", *arguments]
    try:
        # In a file and not in memory: how much it says is up to the file that it opened.
        with tempfile.TemporaryFile() as answer:
            subprocess.run(  # noqa: S603 - our own module, and no shell
                command,
                stdout=answer,
                stderr=subprocess.DEVNULL,
                timeout=seconds,
                check=True,
                env=environment,
            )
            answer.seek(0)
            said = answer.read(ANSWER + 1)
    except subprocess.SubprocessError as exc:
        # Below zero, the number of a signal: -9 is a system without enough memory. What the process
        # wrote is not repeated: the file may have written it.
        code = getattr(exc, "returncode", None)
        reason = f"longer than {seconds} seconds" if code is None else f"exit code {code}"
        logger.warning("a file could not be read", task=task, kind=kind, reason=reason)
        raise Failed from exc
    if len(said) > ANSWER:
        logger.warning("a file could not be read", task=task, kind=kind, reason="too much to say")
        raise Failed
    took = round(time.monotonic() - started, 1)
    logger.debug("a file was read", task=task, kind=kind, seconds=took)
    return said
