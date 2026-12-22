"""Open a file in a process of its own: one made to do harm only takes that process down."""

import os
import subprocess
import sys
from pathlib import Path


class Failed(Exception):
    """The process did not do its work. Why does not matter: the file may be a trap."""


def run(module: str, *arguments: str, seconds: int) -> bytes:
    """Run a module of the application, and return what it prints."""
    root = str(Path(__file__).resolve().parents[2])
    # Nothing about the instance. Windows cannot start Python without SYSTEMROOT.
    system = {name: os.environ[name] for name in ("SYSTEMROOT",) if name in os.environ}
    environment = {"PYTHONPATH": root, "PYTHONDONTWRITEBYTECODE": "1", **system}
    command = [sys.executable, "-m", f"slicebook.metadata{module}", *arguments]
    try:
        done = subprocess.run(  # noqa: S603 - our own module, and no shell
            command, capture_output=True, timeout=seconds, check=True, env=environment
        )
    except subprocess.SubprocessError as exc:
        raise Failed from exc
    return done.stdout
