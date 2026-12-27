"""Slicebook: self-hosted home for 3D printing projects, and all it takes to make them again."""

import os
from pathlib import Path


def _read_version() -> str:
    """The running version: the image's build argument, else the repository VERSION file."""
    if baked := os.environ.get("APP_VERSION"):
        return baked
    try:
        version_file = Path(__file__).resolve().parents[2] / "VERSION"
        return version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return "0.0.0-dev"


__version__ = _read_version()
