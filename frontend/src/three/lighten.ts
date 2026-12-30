import { MeshoptSimplifier } from 'meshoptimizer/simplifier';

import type { Light } from './light';
import { MOST_COLORS } from './light';
import { check, checked, type Offset, UNPAINTED } from './mesh';
import { Indices, Numbers } from './numbers';

/** How far the surface may move, in mm: a quarter of a layer, which no printer shows. */
const CLOSE = 0.05;
/** On a small object, this share of its size instead. */
const SHARE = 1 / 400;
/** Triangles that any device can draw. Beyond, the surface may move a little more. */
const MOST = 400_000;
const FURTHER = 6;

/** Whether this browser can do it. Some refuse compiled programs, for safety. */
export async function canLighten(): Promise<boolean> {
  if (!MeshoptSimplifier.supported) return false;
  try {
    await MeshoptSimplifier.ready;
    return true;
  } catch {
    return false;
  }
}

/** Takes an object piece after piece, and only keeps what a screen can show of it. */
export class Lightener {
  private readonly points = new Numbers();
  private readonly corners = new Indices();
  private readonly codes = new Indices();
  private readonly min = [Infinity, Infinity, Infinity] as Offset;
  private readonly max = [-Infinity, -Infinity, -Infinity] as Offset;
  private origin?: Offset;
  private volume = 0;
  /** Triangles taken so far. */
  taken = 0;

  /** Add triangles, nine numbers each, with their colours when there are any (threemf.ts). */
  take(positions: Float32Array, codes?: Uint32Array): void {
    this.taken += positions.length / 9;
    this.measure(checked(positions));
    check(...this.min.map((low, axis) => [low, this.max[axis] as number] as const));
    // Without a colour, corners at the same place become one point.
    const same = MeshoptSimplifier.generatePositionRemap(positions, 3);
    const span = Math.hypot(...[0, 1, 2].map((axis) => extent(positions, axis)));
    const error = Math.min(CLOSE, span * SHARE);
    const places = new Map<number, number>();
    for (const [code, triangles] of byColor(same, codes)) {
      const [kept] = MeshoptSimplifier.simplify(triangles, positions, 3, 0, error, [
        'LockBorder', 'ErrorAbsolute', 'Sparse',
      ]);
      for (const corner of kept) {
        let place = places.get(corner);
        if (place === undefined) {
          place = this.points.length / 3;
          places.set(corner, place);
          this.points.three(
            positions[corner * 3] as number, positions[corner * 3 + 1] as number, positions[corner * 3 + 2] as number,
          );
        }
        this.corners.one(place);
      }
      for (let i = 0; i < kept.length; i += 3) this.codes.one(code);
    }
  }

  /** Everything taken, standing in the middle of the plate. Nothing when it cannot be told. */
  done(): Light | undefined {
    const [points, corners, codes] = this.shorten();
    const colors = [...new Set(codes)];
    if (!corners.length || colors.length > MOST_COLORS) return undefined;
    const [x, y, z] = [0, 1, 2].map((axis) => (this.max[axis] as number) - (this.min[axis] as number)) as Offset;
    const [left, front, bottom] = this.min;
    for (let i = 0; i < points.length; i += 3) {
      points[i] = (points[i] as number) - left - x / 2;
      points[i + 1] = (points[i + 1] as number) - front - y / 2;
      points[i + 2] = (points[i + 2] as number) - bottom;
    }
    const alone = colors.length === 1;
    const hex = (code: number) => (code ? `#${(code - 1).toString(16).padStart(6, '0')}` : UNPAINTED);
    const ranks = new Map(colors.map((code, rank) => [code, rank]));
    return {
      points,
      corners,
      palette: alone && !colors[0] ? [] : colors.map(hex),
      colors: alone ? undefined : Uint8Array.from(codes, (code) => ranks.get(code) as number),
      shape: { x, y, z, volume: Math.abs(this.volume) / 6 },
    };
  }

  private measure(positions: Float32Array): void {
    const at = (i: number) => positions[i] as number;
    this.origin ??= [at(0), at(1), at(2)];
    // From a point of the object: far from it, the sum would lose its precision.
    const [ox, oy, oz] = this.origin;
    let volume = 0;
    for (let i = 0; i < positions.length; i += 9) {
      const [ax, ay, az] = [at(i) - ox, at(i + 1) - oy, at(i + 2) - oz];
      const [bx, by, bz] = [at(i + 3) - ox, at(i + 4) - oy, at(i + 5) - oz];
      const [cx, cy, cz] = [at(i + 6) - ox, at(i + 7) - oy, at(i + 8) - oz];
      volume += ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx);
    }
    this.volume += volume;
    for (let axis = 0; axis < 3; axis += 1) {
      for (let i = axis; i < positions.length; i += 3) {
        const value = at(i);
        if (value < (this.min[axis] as number)) this.min[axis] = value;
        if (value > (this.max[axis] as number)) this.max[axis] = value;
      }
    }
  }

  /** Once more over the whole, for the few objects that are still too heavy. */
  private shorten(): [Float32Array, Uint32Array, Uint32Array] {
    const [points, corners, codes] = [this.points.done(), this.corners.done(), this.codes.done()];
    const total = corners.length / 3;
    if (total <= MOST) return [points, corners, codes];
    const [left, colors] = [new Indices(), new Indices()];
    for (const [code, triangles] of byColor(corners, codes)) {
      const target = Math.floor(((triangles.length / 3) * MOST) / total) * 3;
      const [kept] = MeshoptSimplifier.simplify(triangles, points, 3, target, CLOSE * FURTHER, [
        'LockBorder', 'ErrorAbsolute', 'Sparse',
      ]);
      for (const corner of kept) left.one(corner);
      for (let i = 0; i < kept.length; i += 3) colors.one(code);
    }
    return [points, left.done(), colors.done()];
  }
}

function extent(positions: Float32Array, axis: number): number {
  let [low, high] = [Infinity, -Infinity];
  for (let i = axis; i < positions.length; i += 3) {
    const value = positions[i] as number;
    if (value < low) low = value;
    if (value > high) high = value;
  }
  return high - low;
}

/** The corners of the triangles of each colour, without those that have no surface. */
function byColor(corners: Uint32Array, codes?: Uint32Array): Map<number, Uint32Array> {
  const lists = new Map<number, Indices>();
  for (let i = 0; i < corners.length; i += 3) {
    const [a, b, c] = [corners[i] as number, corners[i + 1] as number, corners[i + 2] as number];
    if (a === b || b === c || a === c) continue;
    const code = codes?.[i / 3] ?? 0;
    let list = lists.get(code);
    if (!list) lists.set(code, (list = new Indices()));
    list.three(a, b, c);
  }
  return new Map([...lists].map(([code, list]) => [code, list.done()]));
}
