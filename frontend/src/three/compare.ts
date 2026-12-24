import { BufferAttribute, BufferGeometry, DoubleSide, type Intersection, Ray, Vector3 } from 'three';
import { MeshBVH } from 'three-mesh-bvh';

import { boundsOf, centring, measure, move, type Offset, type Shape } from './mesh';
import { Numbers } from './numbers';
import { shareOf } from './shared';

/** Closer than this, in mm, two surfaces are the same. */
const SAME = 0.05;
/** Rays through each object to work the volumes out. */
const RAYS = 6_000;
/** Cosine of the angle under which two triangles make a single surface. */
const FLAT = 0.999;
const MAX_CUTS = 16;
/** Beyond this many triangles, they are painted whole rather than cut along the change. */
const FINE = 400_000;
/** Pieces after which nothing is cut any more, so that the work always ends. */
const MOST = 300_000;
/** Triangles, or edges, between two signs of life. */
const BREATH = 1024;

/** The surfaces of one version, and which of them the other version does not have. */
interface Marked {
  positions: Float32Array;
  /** One byte for each triangle: 1 when it stands outside the other version. */
  outside: Uint8Array;
}

export interface Difference {
  current: Marked;
  /** What is gone, taken from the surface of the previous version. */
  gone: Float32Array;
  /** Volumes in mm3. */
  added: number;
  removed: number;
  before: Shape;
  after: Shape;
  /** Nothing changed in the shape, and whether the colours of what stayed did. */
  same: boolean;
  recolored: boolean;
}

/** Edges where two triangles do not lie flat, each as a triangle without surface. */
function sharpEdges(
  positions: Float32Array, distance: (point: Vector3) => number, alive: () => void,
): Float32Array {
  const at = (i: number) => positions[i] as number;
  const points = new Map<string, number>();
  const known = new Map<number, { normal: Vector3; from: number; to: number }>();
  const numbers = new Numbers();
  const [a, b, c] = [new Vector3(), new Vector3(), new Vector3()];
  const add = (from: number, to: number) => {
    const [start, end] = [positions.subarray(from, from + 3), positions.subarray(to, to + 3)];
    numbers.push(...start, ...end, ...end);
  };
  for (let i = 0; i < positions.length; i += 9) {
    if (i % (9 * BREATH) === 0) alive();
    const names = [0, 3, 6].map((k) => {
      const key = [0, 1, 2].map((axis) => Math.round(at(i + k + axis) * 200)).join();
      const name = points.get(key) ?? points.size;
      points.set(key, name);
      return name;
    });
    a.fromArray(positions, i);
    b.fromArray(positions, i + 3).sub(a);
    c.fromArray(positions, i + 6).sub(a);
    const normal = b.clone().cross(c);
    // A triangle without surface has no direction, and hides nothing.
    const solid = normal.length() > 1e-9;
    normal.normalize();
    for (let k = 0; k < 3; k += 1) {
      const [one, two] = [names[k] as number, names[(k + 1) % 3] as number];
      if (one === two) continue;
      const name = Math.min(one, two) * 2 ** 26 + Math.max(one, two);
      const [from, to] = [i + k * 3, i + ((k + 1) % 3) * 3];
      const other = known.get(name);
      if (!other) known.set(name, { normal, from, to });
      else {
        known.delete(name);
        if (!solid || other.normal.dot(normal) < FLAT) add(from, to);
      }
    }
  }
  // What is left belongs to one triangle only. Often a neighbour with other corners goes on in the
  // same plane, which programs write all the time.
  const goesOn = (normal: Vector3, from: number, to: number) => {
    a.fromArray(positions, from);
    b.fromArray(positions, to).sub(a);
    // Away from the triangle, in its plane.
    c.copy(b).cross(normal).normalize().multiplyScalar(SAME * 2);
    return [0.1, 0.5, 0.9].every(
      (share) => distance(new Vector3().copy(a).addScaledVector(b, share).add(c)) < SAME / 10,
    );
  };
  let left = 0;
  for (const { normal, from, to } of known.values()) {
    left += 1;
    if (left % BREATH === 0) alive();
    if (!goesOn(normal, from, to)) add(from, to);
  }
  return numbers.done();
}

/** Where a line meets the surface of a body: 1 when it goes in there, -1 when it comes out. */
interface Crossing {
  at: number;
  way: 1 | -1;
}
/** How many bodies a line goes into, less those it comes out of. */
const balance = (line: Crossing[]) => line.reduce((sum, { way }) => sum + way, 0);

/** Not along an axis, where it would run along the walls of most parts. */
const SLANTED = new Vector3(0.3117, 0.5321, 0.7873).normalize();
const BACKWARDS = SLANTED.clone().negate();
const UP = new Vector3(0, 0, 1);

class Solid {
  private readonly tree: MeshBVH;
  private readonly edges?: MeshBVH;
  private readonly nearest = { point: new Vector3(), distance: 0, faceIndex: 0 };

  constructor(positions: Float32Array, alive: () => void) {
    const geometry = new BufferGeometry();
    // The tree sorts its own copy.
    geometry.setAttribute('position', new BufferAttribute(positions.slice(), 3));
    this.tree = new MeshBVH(geometry, { maxDepth: 60, onProgress: alive });
    const edges = sharpEdges(positions, (point) => this.distance(point), alive);
    if (edges.length) {
      const flat = new BufferGeometry();
      flat.setAttribute('position', new BufferAttribute(edges, 3));
      this.edges = new MeshBVH(flat, { maxDepth: 60, onProgress: alive });
    }
  }

  /**
   * Distance from a point to the nearest sharp edge. Between two edges a surface is regular: another
   * one that lies on it does not leave it there.
   */
  toEdge(point: Vector3): number {
    if (!this.edges) return Infinity;
    this.edges.closestPointToPoint(point, this.nearest);
    return this.nearest.distance;
  }

  /** Distance from a point to the surface. */
  distance(point: Vector3): number {
    this.tree.closestPointToPoint(point, this.nearest);
    return this.nearest.distance;
  }

  private crossings(from: Vector3, direction: Vector3): Crossing[] {
    const found = this.tree.raycast(new Ray(from, direction), DoubleSide) as Intersection[];
    return found
      .map(({ distance, face }): Crossing => ({
        at: distance,
        way: face && face.normal.dot(direction) < 0 ? 1 : -1,
      }))
      .sort((a, b) => a.at - b.at);
  }

  /** Whether a point that is not on the surface is out of every body of the solid. */
  excludes(point: Vector3): boolean {
    const ahead = this.crossings(point, SLANTED);
    const out = balance(ahead) === 0;
    const even = ahead.length % 2 === 0;
    if (out === even) return out;
    // Bodies overlap, or some triangles are the wrong way round. In the first case the line tells the
    // same on the other side of the point.
    return balance(this.crossings(point, BACKWARDS)) === balance(ahead) ? out : even;
  }

  /** The heights where a vertical line enters and leaves the solid, whatever the bodies it is made of. */
  heights(x: number, y: number, from: number): number[] {
    const found = this.crossings(new Vector3(x, y, from), UP);
    if (balance(found) === 0) {
      let bodies = 0;
      return found
        .filter(({ way }) => {
          const before = bodies;
          bodies += way;
          return !before || !bodies;
        })
        .map(({ at }) => from + at);
    }
    // Some triangles are the wrong way round: only count. An edge shared by two is crossed once.
    const levels = found
      .map(({ at }) => from + at)
      .filter((z, i, all) => i === 0 || z - (all[i - 1] as number) > 1e-4);
    return levels.length % 2 ? [] : levels;
  }
}

/** Paint the surface of a version, cut finely where the change starts. What both have is on both. */
function mark(
  positions: Float32Array, other: Solid, shared: Uint8Array, reach: number, tell: (share: number) => void,
): Marked {
  const numbers = new Numbers();
  const flags: number[] = [];
  const small = reach / 45;
  const uncut = positions.length / 9 <= FINE;
  const m = new Vector3();
  const e = new Vector3();

  function visit(a: Vector3, b: Vector3, c: Vector3, cuts: number): void {
    const fine = uncut && flags.length < MOST;
    const sides = [a.distanceTo(b), b.distanceTo(c), c.distanceTo(a)];
    const longest = sides.indexOf(Math.max(...sides));
    m.copy(a).add(b).add(c).multiplyScalar(1 / 3);
    const span = Math.max(m.distanceTo(a), m.distanceTo(b), m.distanceTo(c));
    const far = other.distance(m);
    const same = far < SAME;
    let outside: boolean | undefined;
    if (same && other.toEdge(m) > span) {
      // On the other surface, and nothing happens to it before the corners.
      outside = false;
    } else if (far > span + SAME) {
      // The other surface is further than the corners: the whole triangle is on one side.
      outside = other.excludes(m);
    } else if ((sides[longest] as number) <= small || cuts >= MAX_CUTS || !fine) {
      outside = !same && other.excludes(m);
      // Where the two surfaces part, a little finer.
      if (fine && cuts < MAX_CUTS && (sides[longest] as number) > small / 6) {
        for (const corner of [a, b, c]) {
          if (other.distance(e.copy(corner).lerp(m, 0.12)) < SAME === same) continue;
          outside = undefined;
          break;
        }
      }
    }
    if (outside === undefined) {
      const [x, y, z] = [[a, b, c], [b, c, a], [c, a, b]][longest] as [Vector3, Vector3, Vector3];
      const half = x.clone().lerp(y, 0.5);
      visit(x, half, z, cuts + 1);
      visit(half, y, z, cuts + 1);
      return;
    }
    numbers.push(...a.toArray(), ...b.toArray(), ...c.toArray());
    flags.push(outside ? 1 : 0);
  }

  const corner = (i: number) => new Vector3().fromArray(positions, i);
  for (let i = 0; i < positions.length; i += 9) {
    if (shared[i / 9]) {
      numbers.push(...positions.subarray(i, i + 9));
      flags.push(0);
    } else visit(corner(i), corner(i + 3), corner(i + 6), 0);
    if (i % 1800 === 0) tell(i / positions.length);
  }
  return { positions: numbers.done(), outside: Uint8Array.from(flags) };
}

/** Length of `a` that is not in `b`. Both go in, out, in, out... */
function only(a: number[], b: number[]): number {
  let length = 0;
  for (let i = 0; i < a.length; i += 2) {
    const [start, end] = [a[i] as number, a[i + 1] as number];
    length += end - start;
    for (let j = 0; j < b.length; j += 2) {
      const shared = Math.min(end, b[j + 1] as number) - Math.max(start, b[j] as number);
      if (shared > 0) length -= shared;
    }
  }
  return length;
}

/** Matter that is only in one of the two, by sending vertical rays through both. */
function volumes(
  current: Solid, previous: Solid, positions: Float32Array[], alive: () => void, rays = RAYS,
): { added: number; removed: number } {
  const boxes = positions.map(boundsOf);
  const low = (axis: number) => Math.min(...boxes.map(({ min }) => min[axis] as number));
  const high = (axis: number) => Math.max(...boxes.map(({ max }) => max[axis] as number));
  const [x, y, z] = [low(0), low(1), low(2) - 1];
  const [width, depth] = [high(0) - x, high(1) - y];
  let [added, removed] = [0, 0];
  for (let i = 1; i <= rays; i += 1) {
    if (i % 100 === 0) alive();
    // Spread evenly without being aligned, or thin walls would fall between two lines.
    const [u, v] = [(i * 0.7548776662466927) % 1, (i * 0.5698402909980532) % 1];
    const now = current.heights(x + u * width, y + v * depth, z);
    const then = previous.heights(x + u * width, y + v * depth, z);
    added += only(now, then);
    removed += only(then, now);
  }
  const area = (width * depth) / rays;
  return { added: added * area, removed: removed * area };
}

/**
 * Some programs move a part when they save it again. Try the place it was saved at, then the same
 * corner and the same middle, and keep the one with the least difference.
 */
function placesOf(current: Float32Array, previous: Float32Array): Offset[] {
  const [now, then] = [boundsOf(current), boundsOf(previous)];
  const [a, b] = [centring(now), centring(then)];
  return [
    [0, 0, 0],
    [now.min[0] - then.min[0], now.min[1] - then.min[1], now.min[2] - then.min[2]],
    [b[0] - a[0], b[1] - a[1], b[2] - a[2]],
  ];
}

function align(
  current: Float32Array, previous: Float32Array, solid: Solid, candidates: readonly Offset[], alive: () => void,
): Offset {
  const whole = measure(current).volume;
  let best: { offset: Offset; change: number } | undefined;
  for (const offset of candidates) {
    const moved = move(previous, offset);
    const { added, removed } = volumes(solid, new Solid(moved, alive), [current, moved], alive, 800);
    // Mostly the same matter: it did not move.
    if (!best && added + removed < whole * 0.5) return offset;
    if (!best || added + removed < best.change * 0.98) best = { offset, change: added + removed };
  }
  return best?.offset ?? [0, 0, 0];
}

/** Compare two versions of an object, and their colours when there is one for each triangle. */
export function compare(
  current: Float32Array, original: Float32Array, tell: (share: number) => void = () => undefined,
  [codes, others]: [current?: Uint32Array, original?: Uint32Array] = [],
): Difference {
  let known = 0;
  const say = (share: number) => {
    known = share;
    tell(share);
  };
  // The page gives up on a worker that says nothing (reader.ts), however far the work is.
  const alive = () => tell(known);
  const places = placesOf(current, original);
  const shared = shareOf([current, codes], [original, others], places, alive);
  if (shared.same) {
    const outside = new Uint8Array(current.length / 9);
    const shape = measure(current);
    const { recolored } = shared;
    return { current: { positions: current, outside }, gone: new Float32Array(), added: 0, removed: 0, before: shape, after: shape, same: true, recolored };
  }
  const now = new Solid(current, alive);
  // Most of it is where it was: there is no better place.
  const settled = shared.part > 0.5;
  const previous = move(original, settled ? shared.offset : align(current, original, now, places, alive));
  const { current: mine, previous: theirs, recolored } = settled ? shared : shareOf([current, codes], [previous, others], [[0, 0, 0]], alive);
  const then = new Solid(previous, alive);
  const after = measure(current);
  const before = measure(previous);
  const reach = Math.hypot(after.x, after.y, after.z);
  const { positions, outside } = mark(previous, now, theirs, reach, (share) => say(share * 0.4));
  const gone = new Numbers();
  for (const [triangle, flag] of outside.entries()) {
    if (flag) gone.push(...positions.subarray(triangle * 9, triangle * 9 + 9));
  }
  const found = volumes(now, then, [current, previous], alive);
  // The difference between the two volumes is known exactly: share what the rays missed. A large
  // gap means that a surface has holes, and that its volume is the one not to trust.
  const gap = (after.volume - before.volume - (found.added - found.removed)) / 2;
  const missed = Math.abs(gap) < 0.1 * (found.added + found.removed) ? gap : 0;
  return {
    current: mark(current, then, mine, reach, (share) => say(0.5 + share * 0.5)),
    gone: gone.done(),
    added: Math.max(0, found.added + missed),
    removed: Math.max(0, found.removed - missed),
    before,
    after,
    same: false,
    recolored,
  };
}
