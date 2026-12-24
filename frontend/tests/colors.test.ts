import { describe, expect, it } from 'vitest';

import { difference, nameOf } from '@/colors';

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

  // Filaments of several makers, and what slicers start with.
  it.each(Object.entries({
    white: ['#FFFFFF', '#F2F2F2', '#E4E7E8', '#FAF9F6'],
    grey: ['#808080', '#A6A9AA', '#5B6579', '#D1D3D5', '#8E9089'],
    black: ['#000000', '#080808', '#26292C', '#161616'],
    beige: ['#F7E6DE', '#E8DBB7', '#D3B7A7', '#DFD1A7'],
    yellow: ['#F2B71C', '#F4EE2A', '#FEC600', '#FFD200', '#E4BD68'],
    orange: ['#FF6A13', '#FA6400', '#F99963', '#F2754E'],
    red: ['#FF0000', '#E72F1D', '#C12E1F', '#911821', '#DE4343'],
    pink: ['#F55A74', '#F5547C', '#EC008C', '#E8AFCF', '#FFC0CB'],
    purple: ['#5E43B7', '#AE96D4', '#950051', '#800080', '#482960'],
    blue: ['#0A2989', '#0086D6', '#56B7E6', '#A3D8E1', '#0000FF', '#042F56'],
    turquoise: ['#00B1B7', '#40E0D0', '#77EDD7', '#009FA1'],
    green: ['#00AE42', '#164B35', '#BECF00', '#61C680', '#3F8E43', '#68724D'],
    brown: ['#9D432C', '#6F5034', '#4D3324', '#7D6556', '#804000'],
  }))('are called as people do: %s', (name, all) => {
    expect(all.map((one) => [one, nameOf(one)])).toEqual(all.map((one) => [one, name]));
  });
});
