"""How different two colours look. The interface works it out in the same way (colors.ts).

The distance between their red, green and blue says little: it puts a pure red further from the red
of a real spool than a brown from a burgundy. Here, colours are placed as the eye sees them
(CIELAB), and how vivid they are counts for less (CIE94).
"""

import math
from typing import Final

# From the light of a screen to the one that the eye measures, white being 1 everywhere.
_LIGHT: Final = (
    (0.4124564 / 0.95047, 0.3575761 / 0.95047, 0.1804375 / 0.95047),
    (0.2126729, 0.7151522, 0.0721750),
    (0.0193339 / 1.08883, 0.1191920 / 1.08883, 0.9503041 / 1.08883),
)
# Under these, a screen and an eye both answer in a straight line.
_DARK_SCREEN: Final = 0.04045
_DARK_EYE: Final = 216 / 24389


def difference(one: str, other: str) -> float:
    """Between two colours as #rrggbb. Under 1, nobody tells them apart. White and black are 100."""
    (light, red, yellow), (light_too, red_too, yellow_too) = _seen(one), _seen(other)
    vivid, vivid_too = math.hypot(red, yellow), math.hypot(red_too, yellow_too)
    both = math.sqrt(vivid * vivid_too)
    less = vivid - vivid_too
    # What is left of the distance once they are as vivid: another hue.
    hue = max(0.0, (red - red_too) ** 2 + (yellow - yellow_too) ** 2 - less**2)
    return math.hypot(
        light - light_too, less / (1 + 0.045 * both), math.sqrt(hue) / (1 + 0.015 * both)
    )


def _seen(color: str) -> tuple[float, float, float]:
    """How light it is, then from green to red, and from blue to yellow."""
    screen = [_linear(value / 255) for value in bytes.fromhex(color[1:7])]
    x, y, z = (_felt(math.sumprod(row, screen)) for row in _LIGHT)
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


def _linear(value: float) -> float:
    return ((value + 0.055) / 1.055) ** 2.4 if value > _DARK_SCREEN else value / 12.92


def _felt(light: float) -> float:
    return math.cbrt(light) if light > _DARK_EYE else (24389 / 27 * light + 16) / 116
