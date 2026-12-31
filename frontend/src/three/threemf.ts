import { type Mesh, UNPAINTED } from './mesh';
import { Indices, Numbers } from './numbers';
import { unpaint } from './paint';
import { Tags } from './xml';
import { join, Zip } from './zip';

/** Once unpacked. Beyond, the page would run out of memory. */
const LIMIT = 1024 ** 3;
const MAX_DEPTH = 16;
/** Triangles held before they are handed over, for those who take them piece after piece. */
const BATCH = 200_000;
/** The same in the middle of a solid, which is better handed over in one go. */
const HELD = 2_000_000;
/**
 * Triangles of the whole object, once its parts are repeated and its painted colours cut out. The
 * file only says each one once: a few kilobytes could stand for billions.
 */
const MOST = 20_000_000;
/** What placing a part costs, in triangles, even when it holds nothing. */
const PLACING = 100;
/** Between two tags. A name or a drawing may be long, not this long. */
const LONGEST = 16 * 1024 ** 2;
const UNITS: Record<string, number> = {
  micron: 0.001, millimeter: 1, centimeter: 10, inch: 25.4, foot: 304.8, meter: 1000,
};

/** What Cura puts among the objects and does not print: they only change how the others are. */
const UNPRINTED = new Set(['anti_overhang', 'cutting', 'infill', 'support'].map((kind) => `cura:${kind}_mesh`));

type Matrix = number[];
const IDENTITY: Matrix = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0];

interface Placed {
  file: string;
  /** File and number of an object. */
  key: string;
  id: string;
  matrix: Matrix;
}
interface Solid {
  vertices: Numbers;
  /** Three vertices each. */
  triangles: Indices;
  /** By number of triangle: painted by a slicer, or coloured by a CAD program. */
  painted: Map<number, string>;
  colored: Map<number, string>;
  color?: string;
  parts: Placed[];
  hidden?: boolean;
}
interface Part {
  extruder?: number;
  hidden: boolean;
}
interface Settings {
  colors: string[];
  objects: Map<string, Part>;
  /** By object, then by part. */
  parts: Map<string, Map<string, Part>>;
  /** The objects of each plate. */
  plates: Map<number, Set<string>>;
}

const encoder = new TextEncoder();
const [VERTEX, TRIANGLE, PAINT] = ['vertex', 'triangle', 'paint_color'].map((word) =>
  encoder.encode(word),
) as [Uint8Array, Uint8Array, Uint8Array];
const [V, P] = [118, 112];

function matrixOf(text?: string): Matrix {
  const numbers = text?.trim().split(/\s+/).map(Number) ?? [];
  return numbers.length === 12 && numbers.every(Number.isFinite) ? numbers : IDENTITY;
}

/** First `a`, then `b`. */
function combine(a: Matrix, b: Matrix): Matrix {
  const at = (matrix: Matrix, i: number) => matrix[i] as number;
  const result: number[] = [];
  for (let row = 0; row < 4; row += 1) {
    for (let column = 0; column < 3; column += 1) {
      const moved = row === 3 ? at(b, 9 + column) : 0;
      result.push(
        at(a, row * 3) * at(b, column) +
          at(a, row * 3 + 1) * at(b, 3 + column) +
          at(a, row * 3 + 2) * at(b, 6 + column) +
          moved,
      );
    }
  }
  return result;
}

const hex = (color?: string) => /^#[0-9a-f]{6}/i.exec(color ?? '')?.[0].toLowerCase();

/** What the slicers write next to the geometry: colours, parts and plates. */
function readSettings(file: (name: string) => Uint8Array): Settings {
  const settings: Settings = {
    colors: [], objects: new Map(), parts: new Map(), plates: new Map(),
  };
  try {
    const text = new TextDecoder().decode(file('Metadata/project_settings.config'));
    const project = JSON.parse(text || '{}') as { filament_colour?: string[] };
    settings.colors = (project.filament_colour ?? []).map((color) => hex(color) ?? '');
  } catch {
    // Without its colours, the object is still worth showing.
  }
  let object = '';
  let part: Part | undefined;
  let plate = 0;
  const tags = new Tags(file('Metadata/model_settings.config'));
  while (tags.next()) {
    const { name, closing } = tags;
    if (closing) {
      if (name === 'object' || name === 'part') part = settings.objects.get(object);
      if (name === 'object') object = '';
      if (name === 'plate') plate = 0;
      continue;
    }
    const { id = '', subtype = 'normal_part', key, value = '' } = tags.attributes();
    if (name === 'object') {
      object = id;
      part = { hidden: false };
      settings.objects.set(object, part);
      settings.parts.set(object, new Map());
    } else if (name === 'part') {
      // Modifiers, supports and holes are not matter.
      part = { hidden: subtype !== 'normal_part' };
      settings.parts.get(object)?.set(id, part);
    } else if (name === 'plate') {
      plate = settings.plates.size + 1;
      settings.plates.set(plate, new Set());
    } else if (name === 'metadata') {
      if (plate && key === 'object_id') settings.plates.get(plate)?.add(value);
      else if (part && object && key === 'extruder') part.extruder = Number(value) || undefined;
    }
  }
  return settings;
}

function readVertex(tags: Tags, scale: number, vertices: Numbers): void {
  let [x, y, z] = [0, 0, 0];
  while (tags.attribute()) {
    if (tags.nameEnd - tags.nameStart !== 1) continue;
    const letter = tags.bytes[tags.nameStart];
    if (letter === 120) x = tags.number;
    else if (letter === 121) y = tags.number;
    else if (letter === 122) z = tags.number;
  }
  vertices.three(x * scale, y * scale, z * scale);
}

function readTriangle(
  tags: Tags, solid: Solid, colorOf: (id?: string, index?: string) => string | undefined,
): void {
  const number = solid.triangles.length / 3;
  let [a, b, c] = [0, 0, 0];
  let palette: string | undefined;
  let index: string | undefined;
  while (tags.attribute()) {
    const { bytes, nameStart } = tags;
    const [first, second] = [bytes[nameStart], bytes[nameStart + 1]];
    if (first === V) {
      if (second === 49) a = tags.number;
      else if (second === 50) b = tags.number;
      else if (second === 51) c = tags.number;
    } else if (first === P) {
      if (tags.is(PAINT)) {
        if (tags.valueEnd > tags.valueStart) solid.painted.set(number, tags.value);
      } else if (second === 49) index = tags.value;
      else if (second === 105) palette = tags.value;
    }
  }
  solid.triangles.three(a, b, c);
  const color = palette && colorOf(palette, index);
  if (color) solid.colored.set(number, color);
}

/** Read the objects of one .model file, which comes in pieces. */
function readModel(
  path: string, zip: Zip, solids: Map<string, Solid>, told: (bytes: number) => void,
): Placed[] {
  const items: Placed[] = [];
  const palettes = new Map<string, string[]>();
  let palette: string[] | undefined;
  let solid: Solid | undefined;
  let scale = 1;
  let about = '';
  const place = (known: Record<string, string | undefined>): Placed => {
    const id = known.objectid ?? '';
    const file = known['p:path']?.replace(/^\//, '') ?? path;
    return { file, key: `${file}#${id}`, id, matrix: matrixOf(known.transform) };
  };
  const colorOf = (id?: string, index?: string) => palettes.get(id ?? '')?.[Number(index ?? 0)];

  const digest = (bytes: Uint8Array) => {
    const tags = new Tags(bytes);
    while (tags.next()) {
      if (solid && !tags.closing) {
        if (tags.is(VERTEX)) {
          readVertex(tags, scale, solid.vertices);
          continue;
        }
        if (tags.is(TRIANGLE)) {
          readTriangle(tags, solid, colorOf);
          continue;
        }
      }
      const { name, closing } = tags;
      if (closing) {
        if (name === 'object') solid = undefined;
        else if (solid && name === 'metadata' && UNPRINTED.has(about)) solid.hidden = tags.text === 'True';
        continue;
      }
      const known = tags.attributes();
      if (name === 'model') {
        scale = UNITS[known.unit ?? 'millimeter'] ?? 1;
      } else if (name === 'metadata') {
        about = known.name ?? '';
      } else if (name === 'basematerials' || name === 'colorgroup') {
        palette = [];
        palettes.set(known.id ?? '', palette);
      } else if (name === 'base' || name === 'color') {
        palette?.push(hex(known.displaycolor ?? known.color) ?? '');
      } else if (name === 'object') {
        solid = {
          vertices: new Numbers(), triangles: new Indices(), painted: new Map(), colored: new Map(),
          parts: [], color: colorOf(known.pid, known.pindex),
        };
        solids.set(`${path}#${known.id ?? ''}`, solid);
      } else if (name === 'component') {
        solid?.parts.push(place(known));
      } else if (name === 'item' && known.printable !== '0') {
        items.push(place(known));
      }
    }
  };
  /** The end of a piece, in the middle of a tag. */
  let rest: Uint8Array = new Uint8Array();
  zip.read(path, (piece) => {
    const end = piece.lastIndexOf(62) + 1;
    digest(join([rest, piece.subarray(0, end)]));
    rest = end ? piece.slice(end) : join([rest, piece]);
    if (rest.length > LONGEST) throw new Error('a tag without an end');
    told(piece.length);
  });
  return items;
}

/** Triangles, each with a colour or nothing. */
class Painter {
  readonly numbers = new Numbers();
  /** By triangle, as a number: 0 for nothing, or one more than the colour. */
  readonly colors = new Indices();
  private handed = false;

  constructor(private readonly take?: Reading['take']) {}

  /** Hand over what is there, when there is enough or nothing more to come. */
  hand(last = false, least = BATCH): void {
    if (!this.take || !this.colors.length || (last ? !this.handed : this.colors.length < least)) return;
    this.take(this.numbers.view(), this.colors.view());
    this.handed = true;
    this.numbers.clear();
    this.colors.clear();
  }

  static code(color?: string): number {
    return color ? parseInt(color.slice(1), 16) + 1 : 0;
  }

  done(): Mesh {
    const positions = this.numbers.done();
    const codes = this.colors.view();
    const [first = 0] = codes;
    if (codes.every((code) => code === first)) {
      const color = first ? `#${(first - 1).toString(16).padStart(6, '0')}` : undefined;
      return { positions, color };
    }
    const colors = new Uint8Array(codes.length * 3);
    for (let i = 0; i < codes.length; i += 1) {
      const value = (codes[i] || Painter.code(UNPAINTED)) - 1;
      colors[i * 3] = value >> 16;
      colors[i * 3 + 1] = (value >> 8) & 255;
      colors[i * 3 + 2] = value & 255;
    }
    return { positions, colors };
  }
}

type Point = readonly [number, number, number];

/** The points of a solid, at their place. */
function transform(vertices: Float32Array, matrix: Matrix): Float32Array {
  const [a, b, c, d, e, f, g, h, i, tx, ty, tz] = matrix as [
    number, number, number, number, number, number,
    number, number, number, number, number, number,
  ];
  const moved = new Float32Array(vertices.length);
  for (let at = 0; at < vertices.length; at += 3) {
    const [x, y, z] = [vertices[at] as number, vertices[at + 1] as number, vertices[at + 2] as number];
    moved[at] = x * a + y * d + z * g + tx;
    moved[at + 1] = x * b + y * e + z * h + ty;
    moved[at + 2] = x * c + y * f + z * i + tz;
  }
  return moved;
}

export interface Reading {
  /** How far it is, from 0 to 1. */
  tell?: (share: number) => void;
  /**
   * Takes the triangles of a large object piece after piece, nine numbers each, with their colours:
   * 0 for nothing, or one more than the colour. Nothing is then left in the answer. The arrays are
   * used again afterwards.
   */
  take?: (positions: Float32Array, codes: Uint32Array) => void;
}

/**
 * Read a 3MF, with the colours of Bambu Studio, OrcaSlicer and their relatives: by part, then
 * painted. `plate` keeps the objects of one plate, because the others stand far away. The slicers
 * write each object in its own file: only those of the plate are unpacked.
 */
export function readThreeMf(bytes: Uint8Array, plate?: number, { tell, take }: Reading = {}): Mesh {
  const zip = new Zip(bytes);
  const settings = readSettings((name) => zip.all(name));
  const solids = new Map<string, Solid>();
  const seen = new Set<string>();
  let [size, unpacked, expected] = [0, 0, 0];
  const told = (more: number) => {
    unpacked += more;
    if (expected) tell?.(Math.min(1, unpacked / expected));
  };
  /** Read a file the first time that something refers to it. */
  const open = (name: string): Placed[] => {
    if (seen.has(name)) return [];
    seen.add(name);
    size += zip.sizeOf(name);
    if (size > LIMIT) throw new Error('too large once unpacked');
    return readModel(name, zip, solids, told);
  };
  const models = zip.names.filter((name) => /\.model$/i.test(name));
  // Only the main file says what is on the plates.
  const main = models.filter((name) => /^3d\/3dmodel\.model$/i.test(name));
  let items: Placed[] = [];
  expected = zip.sizeOf(main[0] ?? models[0] ?? '');
  for (const name of [...main, ...models]) {
    items = open(name);
    if (items.length) break;
  }
  const chosen = plate === undefined ? undefined : settings.plates.get(plate);
  const placed = items.filter((item) => !chosen || chosen.has(item.id));
  const others = new Set(placed.flatMap((item) => solids.get(item.key)?.parts.map(({ file }) => file) ?? []));
  for (const name of others) if (!seen.has(name)) expected += zip.sizeOf(name);
  const painter = new Painter(take);
  let spent = 0;
  const spend = (triangles: number) => {
    spent += triangles;
    if (spent > MOST) throw new Error('too many triangles');
  };

  function draw(placed: Placed, matrix: Matrix, own: string | undefined, depth: number): void {
    if (depth > MAX_DEPTH) return;
    open(placed.file);
    const solid = solids.get(placed.key);
    if (!solid || solid.hidden) return;
    spend(PLACING + (solid.vertices.length + solid.triangles.length) / 3);
    const color = solid.color ?? own;
    const points = transform(solid.vertices.view(), matrix);
    const triangles = solid.triangles.view();
    const { painted, colored } = solid;
    const plain = Painter.code(color);
    const point = (index: number): Point => [
      points[index] ?? 0, points[index + 1] ?? 0, points[index + 2] ?? 0,
    ];
    const { numbers, colors } = painter;
    numbers.room(triangles.length * 3);
    colors.room(triangles.length / 3);
    for (let i = 0; i < triangles.length; i += 3) {
      const [a, b, c] = [
        (triangles[i] as number) * 3, (triangles[i + 1] as number) * 3, (triangles[i + 2] as number) * 3,
      ];
      const paint = painted.size ? painted.get(i / 3) : undefined;
      if (paint) {
        unpaint(paint, [point(a), point(b), point(c)], (p, q, r, filament) => {
          spend(1);
          for (const [x, y, z] of [p, q, r]) numbers.three(x, y, z);
          colors.one(filament ? Painter.code(settings.colors[filament - 1]) : plain);
          painter.hand(false, HELD);
        });
        continue;
      }
      numbers.three(points[a] ?? 0, points[a + 1] ?? 0, points[a + 2] ?? 0);
      numbers.three(points[b] ?? 0, points[b + 1] ?? 0, points[b + 2] ?? 0);
      numbers.three(points[c] ?? 0, points[c + 1] ?? 0, points[c + 2] ?? 0);
      const own = colored.size ? colored.get(i / 3) : undefined;
      colors.one(own ? Painter.code(own) : plain);
    }
    painter.hand();
    const parts = settings.parts.get(placed.id);
    for (const part of solid.parts) {
      const known = parts?.get(part.id);
      if (known?.hidden) continue;
      const filament = known?.extruder && settings.colors[known.extruder - 1];
      draw(part, combine(part.matrix, matrix), filament || color, depth + 1);
    }
  }

  for (const item of placed) {
    const extruder = settings.objects.get(item.id)?.extruder ?? 1;
    draw(item, item.matrix, settings.colors[extruder - 1], 0);
  }
  painter.hand(true);
  return painter.done();
}
