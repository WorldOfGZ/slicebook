import { boundsOf, centring, type Offset, type Shape } from './mesh';
import type { Surface } from './surface';
import type { Loaded } from './worker';

/** For each axis of the result: the one it comes from, and its direction. */
type Axis = readonly [from: 0 | 1 | 2, sign: 1 | -1];
type Turn = readonly [Axis, Axis, Axis];

/**
 * The sides an object can lie on. The first one is the file as it is, where Z goes up as on a printer.
 * The second one is for CAD programs where Y does, such as SolidWorks: what lies there stands here.
 */
const TURNS: readonly Turn[] = [
  [[0, 1], [1, 1], [2, 1]],
  [[0, 1], [2, -1], [1, 1]],
  [[0, 1], [2, 1], [1, -1]],
  [[2, -1], [1, 1], [0, 1]],
  [[2, 1], [1, 1], [0, -1]],
  [[0, 1], [1, -1], [2, -1]],
];
export const nextSide = (side: number) => (side + 1) % TURNS.length;

/** The same values along other axes. `size` is how many of them a corner has: the others stay. */
function along<T extends Float32Array | Int16Array>(values: T, size: number, turn: Turn, by: Offset = [0, 0, 0]): T {
  const turned = values.slice() as T;
  for (const [axis, [from, sign]] of turn.entries()) {
    const shift = by[axis] as number;
    for (let at = 0; at < values.length; at += size) turned[at + axis] = sign * (values[at + from] as number) + shift;
  }
  return turned;
}

const turnShape = ({ x, y, z, volume }: Shape, turn: Turn): Shape => {
  const sizes = turn.map(([from]) => [x, y, z][from]) as [number, number, number];
  return { x: sizes[0], y: sizes[1], z: sizes[2], volume };
};

/** Where the plate is once turned: right under the object. */
function under({ positions }: Surface, turn: Turn): Offset {
  const { min, max } = boundsOf(positions);
  const end = (low: Offset, high: Offset) =>
    turn.map(([from, sign]) => (sign > 0 ? low[from] : -high[from])) as Offset;
  return centring({ min: end(min, max), max: end(max, min) });
}

/** An object lying on another side. The one it is given stays as it is, for the next time. */
export function turnObject(object: Loaded, side = 0): Loaded {
  const turn = TURNS[side];
  if (!side || !turn) return object;
  return {
    ...object,
    positions: along(object.positions, 3, turn, under(object, turn)),
    normals: along(object.normals, 4, turn),
    shape: turnShape(object.shape, turn),
  };
}

/** The corners of a version lying on another side. Where it stands is for later. */
export function turnPositions(positions: Float32Array, side = 0): Float32Array {
  const turn = TURNS[side];
  return side && turn ? along(positions, 3, turn) : positions;
}
