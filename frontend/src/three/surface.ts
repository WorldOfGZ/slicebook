import { Color } from 'three';

/** Ready to be drawn. */
export interface Surface {
  positions: Float32Array;
  /** Four numbers for each corner, where 32767 stands for 1. The last one is not used. */
  normals: Int16Array;
  /** Four bytes for each corner, as light: red, green, blue and opacity. */
  colors?: Uint8Array;
}

/** Cosine of the angle beyond which an edge is sharp. */
const CREASE = Math.cos(0.42);
/** Points closer than this share their corners, in parts of a mm. */
const PRECISION = 1000;
/** Beyond this many triangles, they are small enough to look smooth as they are. */
const SMOOTH = 600_000;
/** Where more triangles than this meet, the surface is drawn flat. */
const CROWD = 64;
const WHOLE = 32_767;
/** Black filament is drawn dark grey, to stay visible on the dark theme. */
const DARKEST = 0.08;

/** One number for each corner, the same for corners at the same place. */
function weld(positions: Float32Array): { names: Uint32Array; count: number } {
  const corners = positions.length / 3;
  const names = new Uint32Array(corners);
  // At most half full, so that a place is found at once.
  const size = 2 ** Math.ceil(Math.log2(Math.max(corners, 1) * 2));
  /** The first corner of each place, plus one. */
  const table = new Uint32Array(size);
  const grid = new Int32Array(positions.length);
  for (let i = 0; i < positions.length; i += 1) grid[i] = Math.round((positions[i] as number) * PRECISION);
  let count = 0;
  for (let corner = 0; corner < corners; corner += 1) {
    const at = corner * 3;
    const [x, y, z] = [grid[at] as number, grid[at + 1] as number, grid[at + 2] as number];
    let hash = Math.imul(x, 73_856_093) ^ Math.imul(y, 19_349_663) ^ Math.imul(z, 83_492_791);
    hash = Math.imul(hash ^ (hash >>> 15), 0x2c1b3c6d);
    let place = (hash ^ (hash >>> 13)) & (size - 1);
    for (;;) {
      const other = table[place] as number;
      if (!other) {
        table[place] = corner + 1;
        names[corner] = count;
        count += 1;
        break;
      }
      const known = (other - 1) * 3;
      if (grid[known] === x && grid[known + 1] === y && grid[known + 2] === z) {
        names[corner] = names[other - 1] as number;
        break;
      }
      place = (place + 1) & (size - 1);
    }
  }
  return { names, count };
}

/** The direction of the surface at each corner: smooth on a curve, sharp on an edge. */
export function normalsOf(positions: Float32Array): Int16Array {
  const corners = positions.length / 3;
  const faces = new Float32Array(positions.length / 3);
  for (let i = 0; i < positions.length; i += 9) {
    const at = (k: number) => positions[i + k] as number;
    const [ax, ay, az] = [at(3) - at(0), at(4) - at(1), at(5) - at(2)];
    const [bx, by, bz] = [at(6) - at(0), at(7) - at(1), at(8) - at(2)];
    const [x, y, z] = [ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx];
    const length = Math.sqrt(x * x + y * y + z * z) || 1;
    faces[i / 3] = x / length;
    faces[i / 3 + 1] = y / length;
    faces[i / 3 + 2] = z / length;
  }
  const normals = new Int16Array(corners * 4);
  if (corners / 3 > SMOOTH) {
    for (let corner = 0; corner < corners; corner += 1) {
      const face = corner - (corner % 3);
      for (let k = 0; k < 3; k += 1) normals[corner * 4 + k] = (faces[face + k] as number) * WHOLE;
    }
    return normals;
  }
  const { names, count } = weld(positions);
  // The corners of each place, one place after the other.
  const starts = new Uint32Array(count + 1);
  for (const name of names) starts[name + 1] = (starts[name + 1] as number) + 1;
  for (let i = 0; i < count; i += 1) starts[i + 1] = (starts[i + 1] as number) + (starts[i] as number);
  const next = starts.slice(0, count);
  const sorted = new Uint32Array(corners);
  for (let i = 0; i < corners; i += 1) {
    const name = names[i] as number;
    sorted[next[name] as number] = i;
    next[name] = (next[name] as number) + 1;
  }

  for (let corner = 0; corner < corners; corner += 1) {
    const face = corner - (corner % 3);
    const [x, y, z] = [faces[face] as number, faces[face + 1] as number, faces[face + 2] as number];
    const name = names[corner] as number;
    const [from, to] = [starts[name] as number, starts[name + 1] as number];
    let [sx, sy, sz] = [0, 0, 0];
    if (to - from <= CROWD) {
      for (let k = from; k < to; k += 1) {
        const other = (sorted[k] as number) - ((sorted[k] as number) % 3);
        const [ox, oy, oz] = [faces[other] as number, faces[other + 1] as number, faces[other + 2] as number];
        if (x * ox + y * oy + z * oz <= CREASE) continue;
        sx += ox;
        sy += oy;
        sz += oz;
      }
    }
    const length = Math.sqrt(sx * sx + sy * sy + sz * sz);
    if (!length) [sx, sy, sz] = [x, y, z];
    const scale = WHOLE / (length || 1);
    normals[corner * 4] = sx * scale;
    normals[corner * 4 + 1] = sy * scale;
    normals[corner * 4 + 2] = sz * scale;
  }
  return normals;
}

/** A colour that stays visible, as light. */
export function visible(color: string): Color {
  const light = new Color(color);
  const missing = DARKEST - (0.2126 * light.r + 0.7152 * light.g + 0.0722 * light.b);
  if (missing <= 0) return light;
  return light.setRGB(light.r + missing, light.g + missing, light.b + missing);
}

/** Give each corner of a triangle its colour. */
function spread(count: number, pick: (triangle: number) => number): Uint8Array {
  const words = new Uint32Array(count * 3);
  for (let triangle = 0; triangle < count; triangle += 1) {
    words.fill(pick(triangle), triangle * 3, triangle * 3 + 3);
  }
  return new Uint8Array(words.buffer);
}

function pack(color: Color): number {
  const bytes = [color.r, color.g, color.b, 1].map((value) => Math.round(Math.min(1, value) * 255));
  return new Uint32Array(new Uint8Array(bytes).buffer)[0] as number;
}

/** Colours of a file, three bytes for each triangle, as light for each corner. */
export function lightsOf(colors: Uint8Array): Uint8Array {
  // A file has a few colours for a million triangles.
  const known = new Map<number, number>();
  return spread(colors.length / 3, (triangle) => {
    const at = triangle * 3;
    const code =
      ((colors[at] as number) << 16) | ((colors[at + 1] as number) << 8) | (colors[at + 2] as number);
    let light = known.get(code);
    if (light === undefined) {
      light = pack(visible(`#${code.toString(16).padStart(6, '0')}`));
      known.set(code, light);
    }
    return light;
  });
}

/** The same, for colours given by their rank in a list. */
export function palettedLights(ranks: Uint8Array, palette: readonly string[]): Uint8Array {
  const lights = palette.map((color) => pack(visible(color)));
  return spread(ranks.length, (triangle) => lights[ranks[triangle] as number] as number);
}

/** Two colours, for triangles that are marked or not. */
export function paint(marks: Uint8Array, plain: string, marked: string): Uint8Array {
  const [first, second] = [pack(new Color(plain)), pack(new Color(marked))];
  return spread(marks.length, (triangle) => (marks[triangle] ? second : first));
}
