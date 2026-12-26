"""The script that runs these tests in parts (scripts/test_backend.py): it leaves none out."""

import pytest
import test_backend


@pytest.mark.parametrize("count", [1, 3, 7, 50])
def test_every_file_is_in_one_part(count: int) -> None:
    """Whatever their number, and no part is empty: pytest would then run everything."""
    files = [f"tests/test_{number}.py" for number in range(10)]
    parts = test_backend.split(files, count)
    assert sorted(file for part in parts for file in part) == files
    assert all(parts)


@pytest.mark.parametrize(
    ("last", "count"),
    [
        ("595 passed, 1 skipped in 95.79s (0:01:35)", 596),
        ("1 failed, 2 passed, 1 error in 3.10s", 4),
        ("no tests ran in 0.01s", 0),
    ],
)
def test_the_tests_that_ran_are_counted(last: str, count: int) -> None:
    """Those that were skipped too, since pytest lists them."""
    assert test_backend.ran(f"12 passed yesterday\n{last}\n") == count
    assert test_backend.ran("") == 0
