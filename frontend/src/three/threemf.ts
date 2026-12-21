import { unzipSync } from 'fflate';

import { type Mesh, Numbers } from './mesh';
import { unpaint } from './paint';

/** Once unpacked. Beyond, the page would run out of memory. */
const LIMIT = 1024 ** 3;
const MAX_DEPTH = 16;
const UNITS: Record<string, number> = {
  micron: 0.001, millimeter: 1, centimeter: 10, inch: 25.4, foot: 304.8, meter: 1000,
};

type Matrix = number[];
const IDENTITY: Matrix = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0];

interface Placed {
  /** File and number of an object. */
  key: string;
  id: string;
  matrix: Matrix;
}
interface Solid {
  vertices: number[];
  /** Three vertices each. */
  triangles: number[];
  /** By number of triangle: painted by a slicer, or coloured by a CAD program. */
  painted: Map<number, string>;
  colored: Map<number, string>;
  color?: string;
  parts: Placed[];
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

const TAG = /<(\/?)([\w:]+)([^>]*?)\/?>/g;

/** Read one attribute. Much faster than building a document for millions of triangles. */
function attribute(text: string, name: string): string | undefined {
  const start = text.indexOf(` ${name}="`);
  if (start < 0) return undefined;
  const from = start + name.length + 3;
  return text.slice(from, text.indexOf('"', from));
}

function* tags(document: string): Generator<{ name: string; closing: boolean; text: string }> {
  for (const [, slash, name = '', text = ''] of document.matchAll(TAG)) {
    yield { name: name.replace(/^\w+:/, ''), closing: !!slash, text };
  }
}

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
function readSettings(file: (name: string) => string): Settings {
  const settings: Settings = {
    colors: [], objects: new Map(), parts: new Map(), plates: new Map(),
  };
  try {
    const project = JSON.parse(file('Metadata/project_settings.config') || '{}') as {
      filament_colour?: string[];
    };
    settings.colors = (project.filament_colour ?? []).map((color) => hex(color) ?? '');
  } catch {
    // Without its colours, the object is still worth showing.
  }
  let object = '';
  let part: Part | undefined;
  let plate = 0;
  for (const { name, closing, text } of tags(file('Metadata/model_settings.config'))) {
    if (closing) {
      if (name === 'object' || name === 'part') part = settings.objects.get(object);
      if (name === 'object') object = '';
      if (name === 'plate') plate = 0;
    } else if (name === 'object') {
      object = attribute(text, 'id') ?? '';
      part = { hidden: false };
      settings.objects.set(object, part);
      settings.parts.set(object, new Map());
    } else if (name === 'part') {
      // Modifiers, supports and holes are not matter.
      part = { hidden: (attribute(text, 'subtype') ?? 'normal_part') !== 'normal_part' };
      settings.parts.get(object)?.set(attribute(text, 'id') ?? '', part);
    } else if (name === 'plate') {
      plate = settings.plates.size + 1;
      settings.plates.set(plate, new Set());
    } else if (name === 'metadata') {
      const [key, value] = [attribute(text, 'key'), attribute(text, 'value') ?? ''];
      if (plate && key === 'object_id') settings.plates.get(plate)?.add(value);
      else if (part && object && key === 'extruder') part.extruder = Number(value) || undefined;
    }
  }
  return settings;
}

/** Read the objects of one .model file. */
function readModel(path: string, document: string, solids: Map<string, Solid>): Placed[] {
  const items: Placed[] = [];
  const palettes = new Map<string, string[]>();
  let palette: string[] | undefined;
  let solid: Solid | undefined;
  let scale = 1;
  const place = (text: string): Placed => {
    const id = attribute(text, 'objectid') ?? '';
    const file = attribute(text, 'p:path')?.replace(/^\//, '') ?? path;
    return { key: `${file}#${id}`, id, matrix: matrixOf(attribute(text, 'transform')) };
  };
  const colorOf = (id?: string, index?: string) => palettes.get(id ?? '')?.[Number(index ?? 0)];

  for (const { name, closing, text } of tags(document)) {
    if (closing) {
      if (name === 'object') solid = undefined;
    } else if (name === 'vertex') {
      for (const axis of ['x', 'y', 'z']) {
        solid?.vertices.push(Number(attribute(text, axis)) * scale);
      }
    } else if (name === 'triangle' && solid) {
      const number = solid.triangles.length / 3;
      for (const corner of ['v1', 'v2', 'v3']) {
        solid.triangles.push(Number(attribute(text, corner)));
      }
      const paint = attribute(text, 'paint_color');
      if (paint) solid.painted.set(number, paint);
      const color = attribute(text, 'pid') && colorOf(attribute(text, 'pid'), attribute(text, 'p1'));
      if (color) solid.colored.set(number, color);
    } else if (name === 'model') {
      scale = UNITS[attribute(text, 'unit') ?? 'millimeter'] ?? 1;
    } else if (name === 'basematerials' || name === 'colorgroup') {
      palette = [];
      palettes.set(attribute(text, 'id') ?? '', palette);
    } else if (name === 'base' || name === 'color') {
      palette?.push(hex(attribute(text, 'displaycolor') ?? attribute(text, 'color')) ?? '');
    } else if (name === 'object') {
      solid = {
        vertices: [], triangles: [], painted: new Map(), colored: new Map(), parts: [],
        color: colorOf(attribute(text, 'pid'), attribute(text, 'pindex')),
      };
      solids.set(`${path}#${attribute(text, 'id') ?? ''}`, solid);
    } else if (name === 'component') {
      solid?.parts.push(place(text));
    } else if (name === 'item' && attribute(text, 'printable') !== '0') {
      items.push(place(text));
    }
  }
  return items;
}

/** Triangles, each with a colour or nothing. */
class Painter {
  private readonly numbers = new Numbers();
  private readonly colors: (string | undefined)[] = [];

  add(corners: readonly (readonly number[])[], color?: string): void {
    this.numbers.push(...corners.flat());
    this.colors.push(color || undefined);
  }

  done(): Mesh {
    const positions = this.numbers.done();
    const different = new Set(this.colors);
    if (different.size <= 1) return { positions, color: this.colors[0] };
    const colors = new Uint8Array(this.colors.length * 3);
    for (const [index, color] of this.colors.entries()) {
      const value = parseInt((color ?? '#b0b7b9').slice(1), 16);
      colors.set([value >> 16, (value >> 8) & 255, value & 255], index * 3);
    }
    return { positions, colors };
  }
}

/**
 * Read a 3MF, with the colours of Bambu Studio, OrcaSlicer and their relatives: by part, then
 * painted. `plate` keeps the objects of one plate, because the others stand far away.
 */
export function readThreeMf(bytes: Uint8Array, plate?: number): Mesh {
  let size = 0;
  const files = unzipSync(bytes, {
    filter: ({ name, originalSize }) => {
      if (!/\.(model|config)$/i.test(name)) return false;
      size += originalSize;
      if (size > LIMIT) throw new Error('too large once unpacked');
      return true;
    },
  });
  const decoder = new TextDecoder();
  const file = (name: string) => decoder.decode(files[name]);

  const settings = readSettings(file);
  const solids = new Map<string, Solid>();
  let items: Placed[] = [];
  for (const name of Object.keys(files)) {
    if (!name.toLowerCase().endsWith('.model')) continue;
    const found = readModel(name, file(name), solids);
    // Only the main file says what is on the plates.
    if (/^3d\/3dmodel\.model$/i.test(name) || !items.length) items = found.length ? found : items;
  }
  const chosen = plate === undefined ? undefined : settings.plates.get(plate);
  const painter = new Painter();

  function draw(placed: Placed, matrix: Matrix, own: string | undefined, depth: number): void {
    const solid = solids.get(placed.key);
    if (!solid || depth > MAX_DEPTH) return;
    const color = solid.color ?? own;
    const point = (index: number) => {
      const [x, y, z] = [0, 1, 2].map((axis) => solid.vertices[index * 3 + axis] ?? 0) as [
        number, number, number,
      ];
      const [a, b, c, d, e, f, g, h, i, tx, ty, tz] = matrix as [
        number, number, number, number, number, number,
        number, number, number, number, number, number,
      ];
      return [x * a + y * d + z * g + tx, x * b + y * e + z * h + ty, x * c + y * f + z * i + tz] as const;
    };
    for (let i = 0; i < solid.triangles.length; i += 3) {
      const corners = [0, 1, 2].map((k) => point(solid.triangles[i + k] as number)) as [
        ReturnType<typeof point>, ReturnType<typeof point>, ReturnType<typeof point>,
      ];
      const paint = solid.painted.get(i / 3);
      if (!paint) {
        painter.add(corners, solid.colored.get(i / 3) ?? color);
        continue;
      }
      unpaint(paint, corners, (a, b, c, filament) => {
        painter.add([a, b, c], filament ? settings.colors[filament - 1] : color);
      });
    }
    const parts = settings.parts.get(placed.id);
    for (const part of solid.parts) {
      const known = parts?.get(part.id);
      if (known?.hidden) continue;
      const filament = known?.extruder && settings.colors[known.extruder - 1];
      draw(part, combine(part.matrix, matrix), filament || color, depth + 1);
    }
  }

  for (const item of items) {
    if (chosen && !chosen.has(item.id)) continue;
    const extruder = settings.objects.get(item.id)?.extruder ?? 1;
    draw(item, item.matrix, settings.colors[extruder - 1], 0);
  }
  return painter.done();
}
