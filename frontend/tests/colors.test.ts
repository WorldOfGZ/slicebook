import { describe, expect, it } from 'vitest';

import { difference } from '@/colors';

describe('colours', () => {
  // The server has the same numbers (backend/tests/test_colors.py).
  it.each([
    ['#112233', '#112233', 0],
    ['#000000', '#ffffff', 100],
    // The red of a slicer, and the one of a real spool: the same name.
    ['#ff0000', '#e72f1d', 4.21],
    // A brown and a burgundy: closer than these reds for a computer, and not for an eye.
    ['#804000', '#911821', 16.79],
    ['#f0b010', '#2f6f8f', 64.16],
    ['#000000', '#080808', 2.19],
  ])('are compared as the eye does: %s and %s', (one, other, expected) => {
    expect(difference(one, other)).toBeCloseTo(expected, 2);
    expect(difference(other, one)).toBeCloseTo(expected, 2);
  });
});
