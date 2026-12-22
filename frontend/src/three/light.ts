import { gunzipSync, gzipSync } from 'fflate';

import type { Shape } from './mesh';

/**
 * Light copies of large objects (docs/adr/0019): a few hundred kilobytes in place of 50 MB. The
 * server checks the same format in metadata/light.py.
 */
export interface Light {
  /** Three numbers for each point, in mm. */
  points: Float32Array;
  /** Three points for each triangle. */
  corners: Uint32Array;
  /** As #rrggbb. None when the file gives none, a single one for the whole object. */
  palette: string[];
  /** The colour of each triangle, when there are several. */
  colors?: Uint8Array;
  shape: Shape;
}

const MARK = 0x31424c53;
const HEADER = 56;
/** Steps of a side of the object. */
const STEPS = 65_535;
export const MOST_COLORS = 255;

function layout(points: number, triangles: number, colors: number) {
  const positions = HEADER + colors * 4;
  const end = positions + points * 6;
  const corners = end + (end % 4);
  const marks = corners + triangles * 12;
  return { positions, corners, marks, size: marks + (colors > 1 ? triangles : 0) };
}

export function encode({ points, corners, palette, colors, shape }: Light): Uint8Array {
  const [count, triangles] = [points.length / 3, corners.length / 3];
  const { positions, corners: cornersAt, marks, size } = layout(count, triangles, palette.length);
  const bytes = new Uint8Array(size);
  const view = new DataView(bytes.buffer);
  const low = [0, 1, 2].map((axis) => {
    let least = Infinity;
    for (let i = axis; i < points.length; i += 3) least = Math.min(least, points[i] as number);
    return least;
  }) as [number, number, number];
  // A little more than the object: a rounded corner must not go past the last step.
  const step = Math.fround((Math.max(shape.x, shape.y, shape.z) * 1.001) / STEPS) || 1e-6;
  view.setUint32(0, MARK, true);
  [count, triangles, palette.length].forEach((value, i) => view.setUint32(4 + i * 4, value, true));
  [...low, step, shape.x, shape.y, shape.z].forEach((value, i) => view.setFloat32(16 + i * 4, value, true));
  view.setFloat64(48, shape.volume, true);
  palette.forEach((color, i) => {
    const code = parseInt(color.slice(1), 16);
    bytes.set([code >> 16, (code >> 8) & 255, code & 255], HEADER + i * 4);
  });
  const steps = new Uint16Array(points.length);
  for (let i = 0; i < points.length; i += 1) {
    steps[i] = Math.min(STEPS, Math.round(((points[i] as number) - (low[i % 3] as number)) / step));
  }
  bytes.set(new Uint8Array(steps.buffer), positions);
  bytes.set(new Uint8Array(corners.buffer, corners.byteOffset, corners.byteLength), cornersAt);
  if (colors && palette.length > 1) bytes.set(colors, marks);
  return gzipSync(bytes, { level: 6 });
}

export function decode(packed: Uint8Array): Light {
  const bytes = gunzipSync(packed);
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (bytes.length < HEADER || view.getUint32(0, true) !== MARK) throw new Error('not a light copy');
  const [count, triangles, colors] = [4, 8, 12].map((at) => view.getUint32(at, true)) as [number, number, number];
  const at = layout(count, triangles, colors);
  if (bytes.length !== at.size) throw new Error('damaged light copy');
  const numbers = Array.from({ length: 7 }, (_, i) => view.getFloat32(16 + i * 4, true));
  const [step = 1, x = 0, y = 0, z = 0] = numbers.slice(3);
  // Copied: numbers of several bytes have to start at the right place.
  const steps = new Uint16Array(bytes.slice(at.positions, at.positions + count * 6).buffer);
  const points = new Float32Array(steps.length);
  for (let i = 0; i < steps.length; i += 1) {
    points[i] = (numbers[i % 3] as number) + (steps[i] as number) * step;
  }
  return {
    points,
    corners: new Uint32Array(bytes.slice(at.corners, at.marks).buffer),
    palette: Array.from({ length: colors }, (_, i) => {
      const code = view.getUint32(HEADER + i * 4, false) >>> 8;
      return `#${code.toString(16).padStart(6, '0')}`;
    }),
    colors: colors > 1 ? bytes.slice(at.marks) : undefined,
    shape: { x, y, z, volume: view.getFloat64(48, true) },
  };
}
