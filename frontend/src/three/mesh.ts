/** Triangles one after the other: nine coordinates each, in mm. */
export interface Mesh {
  positions: Float32Array;
  /** Three bytes for each triangle, when the file gives several colours. */
  colors?: Uint8Array;
  /** The colour of the whole object, when the file gives a single one. */
  color?: string;
}

/** What a file leaves without a colour, next to parts that have one. */
export const UNPAINTED = '#b0b7b9';

export interface Shape {
  x: number;
  y: number;
  z: number;
  /** In mm3. */
  volume: number;
}

export interface Bounds {
  min: [number, number, number];
  max: [number, number, number];
}

export function boundsOf(positions: Float32Array): Bounds {
  const min: Bounds['min'] = [Infinity, Infinity, Infinity];
  const max: Bounds['max'] = [-Infinity, -Infinity, -Infinity];
  for (let axis = 0; axis < 3; axis += 1) {
    let [low, high] = [Infinity, -Infinity];
    for (let i = axis; i < positions.length; i += 3) {
      const value = positions[i] as number;
      if (value < low) low = value;
      if (value > high) high = value;
    }
    [min[axis], max[axis]] = [low, high];
  }
  return { min, max };
}

/** In mm: a kilometre. Beyond, a file is damaged, or was made to keep a browser busy. */
const WIDEST = 1e6;

/** Refuse what is not the size of an object. Not the place: a map may be drawn far from the origin. */
export function check(...ranges: (readonly [low: number, high: number])[]): void {
  // Written this way, what is not a number is refused too.
  if (!ranges.every(([low, high]) => high - low <= WIDEST)) throw new Error('not the size of an object');
}

/** The same for what was just read. */
export function checked(positions: Float32Array): Float32Array {
  const { min, max } = boundsOf(positions);
  check(...min.map((low, axis) => [low, max[axis] as number] as const));
  // Comparisons skip what is not a number.
  for (let i = 0; i < positions.length; i += 1) {
    if (Number.isNaN(positions[i])) throw new Error('not a number');
  }
  return positions;
}

/** Size and volume. The volume of a mesh with holes in its surface is only an estimate. */
export function measure(positions: Float32Array): Shape {
  const { min, max } = boundsOf(positions);
  const at = (i: number) => positions[i] as number;
  // From a corner of the object: far from it, the sum would lose its precision.
  const [ox, oy, oz] = min;
  let volume = 0;
  for (let i = 0; i < positions.length; i += 9) {
    const [ax, ay, az] = [at(i) - ox, at(i + 1) - oy, at(i + 2) - oz];
    const [bx, by, bz] = [at(i + 3) - ox, at(i + 4) - oy, at(i + 5) - oz];
    const [cx, cy, cz] = [at(i + 6) - ox, at(i + 7) - oy, at(i + 8) - oz];
    volume +=
      ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx);
  }
  return {
    x: max[0] - min[0],
    y: max[1] - min[1],
    z: max[2] - min[2],
    volume: Math.abs(volume) / 6,
  };
}

export type Offset = [number, number, number];

/** What stands an object in the middle of the plate. */
export function centring({ min, max }: Bounds): Offset {
  return [-(min[0] + max[0]) / 2, -(min[1] + max[1]) / 2, -min[2]];
}

export function move(positions: Float32Array, [x, y, z]: Offset): Float32Array {
  const moved = new Float32Array(positions.length);
  for (let i = 0; i < positions.length; i += 3) {
    moved[i] = (positions[i] as number) + x;
    moved[i + 1] = (positions[i + 1] as number) + y;
    moved[i + 2] = (positions[i + 2] as number) + z;
  }
  return moved;
}
