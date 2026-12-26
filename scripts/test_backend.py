"""Run the tests of the server in parts, several at once, then check the coverage of them all.

They are the tests that ``pytest`` runs alone, in a third of the time. pytest lists them first:
the parts have to add up to that number, so that a test cannot be left out without a word.

Usage: python scripts/test_backend.py [how many at once]
"""

import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
PYTEST = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--cov-report="]
COVERAGE = [sys.executable, "-m", "coverage"]
AT_ONCE = 6
# Small ones: whoever ends early takes another, and nobody waits for the longest.
PARTS_EACH = 3
FOUND = re.compile(r"^(\d+) tests? collected", re.MULTILINE)
RESULT = re.compile(r"(\d+) (?:passed|failed|skipped|errors?|xfailed|xpassed)\b")


def split(files: list[str], count: int) -> list[list[str]]:
    """Deal the files like cards. Neighbours look alike, long ones too: they end up apart."""
    return [part for first in range(count) if (part := files[first::count])]


def ran(output: str) -> int:
    """How many tests the last line of pytest speaks of."""
    lines = output.strip().splitlines()
    return sum(int(number) for number in RESULT.findall(lines[-1])) if lines else 0


def run(command: list[str], coverage: Path) -> tuple[int, str]:
    """Run a command next to the tests, and give its code and what it says."""
    done = subprocess.run(  # noqa: S603 - the words are ours
        command,
        cwd=BACKEND,
        env={**os.environ, "COVERAGE_FILE": str(coverage)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return done.returncode, done.stdout + done.stderr


def test(files: list[str], number: int, folder: Path) -> tuple[bool, int]:
    """Run some files, and say how it went: in one line, or in full when it went wrong."""
    begun = time.monotonic()
    own = ["--cov-fail-under=0", f"--basetemp={folder / f'tmp{number}'}"]
    code, output = run([*PYTEST, *own, *files], folder / f".coverage.{number}")
    last = output.strip().splitlines()[-1:] if code == 0 else [output]
    print(f"part {number}, {time.monotonic() - begun:.0f} s:", *last, flush=True)
    return code == 0, ran(output)


def main() -> int:
    at_once = int(sys.argv[1]) if sys.argv[1:] else min(os.process_cpu_count() or 1, AT_ONCE)
    with tempfile.TemporaryDirectory(prefix="slicebook-tests-", ignore_cleanup_errors=True) as name:
        folder = Path(name)
        code, listed = run([*PYTEST, "--collect-only", "--no-cov"], folder / ".coverage")
        total = FOUND.search(listed)
        if code or not total:
            print(listed)
            return 1
        files = sorted({line.split("::")[0] for line in listed.splitlines() if "::" in line})
        parts = split(files, at_once * PARTS_EACH)
        print(f"{total[0]} in {len(files)} files, {at_once} parts at once", flush=True)
        with ThreadPoolExecutor(at_once) as pool:
            results = list(pool.map(test, parts, range(1, len(parts) + 1), [folder] * len(parts)))
        run([*COVERAGE, "combine", str(folder)], folder / ".coverage")
        enough, report = run(
            [*COVERAGE, "report", "--skip-covered", "--show-missing"], folder / ".coverage"
        )
        print(report)
    good = all(passed for passed, _ in results)
    count = sum(number for _, number in results)
    if good and count != int(total[1]):
        print(f"{count} tests ran, and pytest found {total[1]}")
        good = False
    print(f"{count} tests ran" if good and not enough else "Not good: see above")
    return 0 if good and not enough else 1


if __name__ == "__main__":
    raise SystemExit(main())
