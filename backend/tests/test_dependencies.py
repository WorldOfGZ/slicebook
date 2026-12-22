"""What is installed is what was chosen, to the last indirect package."""

import re

import lock_dependencies
import pytest
from lock_dependencies import BACKEND


@pytest.mark.parametrize("name", lock_dependencies.FILES)
def test_the_lock_follows_the_requirements(name: str) -> None:
    """Otherwise the image would run something else than what is written: run the script again."""
    chosen = lock_dependencies.pins(BACKEND / f"{name}.txt")
    locked = lock_dependencies.pins(BACKEND / f"{name}.lock")
    assert len(chosen) > 3
    assert {package: locked.get(package) for package in chosen} == chosen


def test_every_package_has_its_fingerprints() -> None:
    """pip refuses a package whose content changed since."""
    for name in lock_dependencies.FILES:
        text = (BACKEND / f"{name}.lock").read_text(encoding="utf-8")
        for block in re.split(r"^(?=[A-Za-z])", text, flags=re.MULTILINE)[1:]:
            assert "--hash=sha256:" in block, block.splitlines()[0]


def test_what_is_tested_is_what_runs() -> None:
    """The same versions in the image and here."""
    runs, tested = (
        lock_dependencies.pins(BACKEND / f"{name}.lock") for name in lock_dependencies.FILES
    )
    assert {package: tested.get(package) for package in runs} == runs
