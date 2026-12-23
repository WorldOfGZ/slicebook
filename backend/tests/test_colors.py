"""How different two colours look. The interface has the same numbers (tests/colors.test.ts)."""

import pytest

from slicebook.services.colors import difference


@pytest.mark.parametrize(
    ("one", "other", "expected"),
    [
        ("#112233", "#112233", 0),
        ("#000000", "#ffffff", 100),
        # The red of a slicer, and the one of a real spool: the same name.
        ("#ff0000", "#e72f1d", 4.21),
        # A brown and a burgundy: closer than these reds for a computer, and not for an eye.
        ("#804000", "#911821", 16.79),
        ("#f0b010", "#2f6f8f", 64.16),
        ("#000000", "#080808", 2.19),
    ],
)
def test_colours_are_compared_as_the_eye_does(one: str, other: str, expected: float) -> None:
    """In both directions."""
    assert difference(one, other) == pytest.approx(expected, abs=0.01)
    assert difference(other, one) == pytest.approx(expected, abs=0.01)
