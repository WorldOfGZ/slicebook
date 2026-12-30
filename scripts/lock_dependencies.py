#!/usr/bin/env python3
"""Write down the exact version and the fingerprints of every Python package, even indirect ones.

``backend/requirements.txt`` and ``requirements-dev.txt`` are written by hand: what we chose.
The ``.lock`` files next to them are what the image and the tests install, and nothing else. They
hold for every system, and pip refuses a package whose content changed.

    python scripts/lock_dependencies.py             after a change of the requirements
    python scripts/lock_dependencies.py --upgrade   also take the last indirect versions
    python scripts/lock_dependencies.py --young x   take x even when it was just published

A version that was just published can wait: UV_EXCLUDE_NEWER="5 days" leaves it out, and the weekly
update says so. --young is for the fix of a flaw, and for what the lists already have.

What moved is printed, so that it can be read about before it is tested.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
FILES = ("requirements", "requirements-dev")
_PIN = re.compile(r"^([A-Za-z0-9][\w.-]*)(?:\[[\w,-]+\])?==([^\s;\\]+)", re.MULTILINE)


def pins(path: Path) -> dict[str, str]:
    """The packages of a file, with their version."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    return {name.lower().replace("_", "-"): version for name, version in _PIN.findall(text)}


def options(arguments: list[str]) -> list[str]:
    """What uv is asked for, on top of the usual."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--upgrade", action="store_true")
    parser.add_argument("--young", action="append", default=[], metavar="PACKAGE")
    given = parser.parse_args(arguments)
    young = [f"--exclude-newer-package={package}=false" for package in given.young]
    return [*(["--upgrade"] if given.upgrade else []), *young]


def main() -> int:
    asked = options(sys.argv[1:])
    for name in FILES:
        lock = BACKEND / f"{name}.lock"
        before = pins(lock)
        command = [
            *("uv", "pip", "compile", f"{name}.txt", "--output-file", lock.name),
            *("--universal", "--generate-hashes", "--python-version", "3.15", "--quiet"),
            *("--custom-compile-command", "python scripts/lock_dependencies.py", *asked),
        ]
        if name != FILES[0]:
            # What is tested is what runs.
            command += ["--constraint", f"{FILES[0]}.lock"]
        subprocess.run(command, cwd=BACKEND, check=True)  # noqa: S603 - our own command
        after = pins(lock)
        for package in sorted(before.keys() | after.keys()):
            old, new = before.get(package, "-"), after.get(package, "-")
            if old != new:
                print(f"{lock.name}: {package} {old} -> {new}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
