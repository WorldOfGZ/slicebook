import type { Offset } from './mesh';

/** Corners closer than this many parts of a mm are the same: programs write them with rounding. */
const PRECISION = 100;
/** So that round numbers, the most common ones, are far from where rounding hesitates. */
const ASIDE = 0.2718;
const HALF = 2 ** 21;
/** Triangles between two signs of life. */
const BREATH = 4096;

/** A number for each triangle, whatever its first corner. Two that differ get two numbers. */
function namesOf(positions: Float32Array, [x, y, z]: Offset, alive: () => void): Float64Array {
  const names = new Float64Array(positions.length / 9);
  const by = [x, y, z];
  const corners = [0, 0, 0];
  const place = (at: number, axis: number) =>
    Math.round(((positions[at + axis] as number) + (by[axis] as number)) * PRECISION + ASIDE);
  for (let triangle = 0; triangle < names.length; triangle += 1) {
    if (triangle % BREATH === 0) alive();
    for (let corner = 0; corner < 3; corner += 1) {
      const at = triangle * 9 + corner * 3;
      const hash = Math.imul(place(at, 0), 73_856_093) ^ Math.imul(place(at, 1), 19_349_663) ^ Math.imul(place(at, 2), 83_492_791);
      corners[corner] = Math.imul(hash ^ (hash >>> 15), 0x2c1b3c6d) >>> 0;
    }
    // From the smallest, in the same direction: the other way round is another triangle.
    const first = corners.indexOf(Math.min(...corners));
    const [a, b, c] = [0, 1, 2].map((next) => corners[(first + next) % 3]) as [number, number, number];
    const one = Math.imul(a ^ Math.imul(b, 0x9e3779b1), 0x85ebca6b) ^ Math.imul(c, 0xc2b2ae35);
    const two = Math.imul(c ^ Math.imul(a, 0x27d4eb2f), 0x165667b1) ^ b;
    names[triangle] = ((one ^ (one >>> 13)) >>> 0) * HALF + ((two ^ (two >>> 16)) >>> 0) % HALF;
  }
  return names;
}

export interface Shared {
  /** How far the previous version moves to fit. */
  offset: Offset;
  /** One byte for each triangle of a version: 1 when the other one has it as well. */
  current: Uint8Array;
  previous: Uint8Array;
  /** Part of the current version that did not change, from 0 to 1. */
  part: number;
  /** Nothing changed but, maybe, the colours. */
  same: boolean;
  /** Whether a triangle that both have changed its colour, when each has a code. */
  recolored: boolean;
}

/**
 * The triangles that two versions have in common, at the place where they have the most. Most of an
 * object stays as it was from one version to the next, and does not need a longer look. `alive` is
 * called all along: with millions of triangles, it takes longer than the page waits without any news.
 */
export function shareOf(
  [current, codes]: [Float32Array, Uint32Array?], [previous, others]: [Float32Array, Uint32Array?], places: readonly Offset[],
  alive: () => void = () => undefined,
): Shared {
  const names = namesOf(current, [0, 0, 0], alive);
  const known = new Map<number, number>();
  for (const [triangle, name] of names.entries()) {
    if (triangle % BREATH === 0) alive();
    known.set(name, codes?.[triangle] ?? 0);
  }
  let best: { offset: Offset; found: number; there: Float64Array } | undefined;
  for (const offset of places) {
    const there = namesOf(previous, offset, alive);
    const found = there.reduce((sum, name) => sum + (known.has(name) ? 1 : 0), 0);
    if (!best || found > best.found) best = { offset, found, there };
    if (found === there.length) break;
  }
  const { offset, there } = best ?? { offset: [0, 0, 0] as Offset, there: new Float64Array() };
  alive();
  const before = new Set(there);
  alive();
  const mine = Uint8Array.from(names, (name) => (before.has(name) ? 1 : 0));
  const theirs = Uint8Array.from(there, (name) => (known.has(name) ? 1 : 0));
  const kept = mine.reduce((sum, one) => sum + one, 0);
  const same = names.length > 0 && kept === names.length && theirs.every(Boolean);
  return {
    offset,
    current: mine,
    previous: theirs,
    part: names.length ? kept / names.length : 0,
    same,
    recolored: there.some((name, triangle) => known.has(name) && known.get(name) !== (others?.[triangle] ?? 0)),
  };
}
