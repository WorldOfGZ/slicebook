/** Triangles one after the other: nine coordinates each, in mm. */
export interface Mesh {
  positions: Float32Array;
  /** Three bytes for each triangle, when the file gives several colours. */
  colors?: Uint8Array;
  /** The colour of the whole object, when the file gives a single one. */
  color?: string;
}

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

/** A list of numbers that grows without copying itself for each triangle. */
export class Numbers {
  private data = new Float32Array(9 * 4096);
  length = 0;

  push(...values: number[]): void {
    if (this.length + values.length > this.data.length) {
      const larger = new Float32Array(this.data.length * 2);
      larger.set(this.data);
      this.data = larger;
    }
    for (const value of values) this.data[this.length++] = value;
  }

  done(): Float32Array {
    return this.data.slice(0, this.length);
  }
}

export function boundsOf(positions: Float32Array): Bounds {
  const min: Bounds['min'] = [Infinity, Infinity, Infinity];
  const max: Bounds['max'] = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < positions.length; i += 1) {
    const axis = i % 3;
    const value = positions[i] as number;
    if (value < (min[axis] as number)) min[axis] = value;
    if (value > (max[axis] as number)) max[axis] = value;
  }
  return { min, max };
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

export function move(positions: Float32Array, offset: Offset): Float32Array {
  const moved = new Float32Array(positions.length);
  for (let i = 0; i < positions.length; i += 1) {
    moved[i] = (positions[i] as number) + (offset[i % 3] as number);
  }
  return moved;
}
