"""What is installed is what was chosen, to the last indirect package."""

import re

import lock_dependencies
import pytest
from lock_dependencies import BACKEND

# Flaws that the audit leaves out, for one version only: docs/dev/dependency-pins.md says why.
LEFT_OUT = {"CVE-2026-137940": ("pillow", "13.0.0")}


@pytest.mark.parametrize("name", lock_dependencies.FILES)
def test_the_lock_follows_the_requirements(name: str) -> None:
    """Otherwise the image would run something else than what is written: run the script again."""
    chosen = lock_dependencies.pins(BACKEND / f"{name}.txt")
    locked = lock_dependencies.pins(BACKEND / f"{name}.lock")
    assert len(chosen) > 3
    assert {package: locked.get(package) for package in chosen} == chosen


def test_a_young_version_is_taken_when_asked() -> None:
    """The others wait, when the variable of uv says so."""
    assert lock_dependencies.options([]) == []
    assert lock_dependencies.options(["--upgrade", "--young", "a", "--young", "b"]) == [
        "--upgrade",
        "--exclude-newer-package=a=false",
        "--exclude-newer-package=b=false",
    ]


def test_every_package_has_its_fingerprints() -> None:
    """pip refuses a package whose content changed since."""
    for name in lock_dependencies.FILES:
        text = (BACKEND / f"{name}.lock").read_text(encoding="utf-8")
        for block in re.split(r"^(?=[A-Za-z])", text, flags=re.MULTILINE)[1:]:
            assert "--hash=sha256:" in block, block.splitlines()[0]


def test_a_flaw_is_left_out_for_one_version_only() -> None:
    """An update may bring its fix: the audit has to look at it again."""
    workflow = (BACKEND.parent / ".github/workflows/security.yml").read_text(encoding="utf-8")
    assert set(re.findall(r"--ignore-vuln[ =](\S+)", workflow)) == set(LEFT_OUT)
    locked = lock_dependencies.pins(BACKEND / "requirements-dev.lock")
    for flaw, (package, version) in LEFT_OUT.items():
        assert locked[package] == version, f"{package} changed: take {flaw} back in the audit"


def test_what_is_tested_is_what_runs() -> None:
    """The same versions in the image and here."""
    runs, tested = (
        lock_dependencies.pins(BACKEND / f"{name}.lock") for name in lock_dependencies.FILES
    )
    assert {package: tested.get(package) for package in runs} == runs


def test_what_builds_the_image_has_its_fingerprint() -> None:
    """A tag can be moved to something else, without a line that changes here."""
    root = BACKEND.parent
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    named = re.findall(r"^(?:# syntax=|FROM (?:--\S+ )?)(\S+)(?:.* AS (\S+))?", dockerfile, re.M)
    stages = {stage for _, stage in named}
    images = [image for image, _ in named if image not in stages]
    assert len(images) == 3
    workflows = [path.read_text(encoding="utf-8") for path in (root / ".github").rglob("*.yml")]
    images += [image for text in workflows for image in re.findall(r"BUILDKIT: (\S+)", text)]
    assert len(images) == 4
    assert [image for image in images if not re.search(r"@sha256:[0-9a-f]{64}$", image)] == []
    actions = [action for text in workflows for action in re.findall(r"uses: ([^.\s]\S+)", text)]
    assert len(actions) > 10
    assert [action for action in actions if not re.search(r"@[0-9a-f]{40}$", action)] == []
