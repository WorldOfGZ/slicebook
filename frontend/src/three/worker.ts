import { compare } from './compare';
import { decode, encode, type Light } from './light';
import { canLighten, Lightener } from './lighten';
import { boundsOf, centring, checked, measure, type Mesh, move, type Shape } from './mesh';
import { type Format, read } from './read';
import { refusalOf } from './refused';
import { lightsOf, normalsOf, palettedLights, type Surface } from './surface';
import { turnPositions } from './turn';

export interface Source {
  url: string;
  format: Format;
  plate?: number;
  /** Where its light copy is, when there is one. */
  light?: string;
  /** Which version it is, to name it when it cannot be compared. */
  number?: number;
  /** The side it lies on. What is read stays in the axes of the file, except to be compared. */
  side?: number;
}
export interface Loaded extends Surface {
  shape: Shape;
  /** A copy to keep for the next time, when the object is a large one. */
  light?: Uint8Array;
  /** The colour that the file gives to the whole object. */
  color?: string;
}
export interface Compared {
  /** Triangles that belong to added matter, one byte each. */
  marks: Uint8Array;
  current: Surface;
  gone: Surface;
  added: number;
  removed: number;
  before: Shape;
  after: Shape;
  /** Nothing changed in the shape, and whether the colours of what stayed did. */
  same: boolean;
  recolored: boolean;
}
export type Question =
  | { kind: 'load'; source: Source }
  | { kind: 'compare'; source: Source; previous: Source };

type Tell = (share: number) => void;

/** Beyond this size in bytes, or this many triangles, an object gets a light copy. */
const LARGE = 2_000_000;
const MANY = 150_000;
/** Share of the work that is waiting for the network, for a file that has to come first. */
const NETWORK = 0.8;

async function fetchAll(url: string, tell?: Tell): Promise<Uint8Array<ArrayBuffer>> {
  const answer = await fetch(url);
  if (!answer.ok) throw await refusalOf(url, answer);
  const size = Number(answer.headers.get('content-length'));
  // Without a size, or packed on the way, nobody knows how much is left.
  if (!size || !answer.body || answer.headers.get('content-encoding')) {
    return new Uint8Array(await answer.arrayBuffer());
  }
  const whole = new Uint8Array(size);
  const reader = answer.body.getReader();
  let at = 0;
  for (let piece = await reader.read(); !piece.done; piece = await reader.read()) {
    whole.set(piece.value, at);
    at += piece.value.length;
    tell?.(at / size);
  }
  if (at !== size) throw new Error('cut short');
  return whole;
}

const files = new Map<string, Promise<Uint8Array<ArrayBuffer>>>();

/** The last files stay in memory: another plate, or a comparison, must not send them again. */
function open(url: string, tell?: Tell): Promise<Uint8Array<ArrayBuffer>> {
  const known = files.get(url);
  files.delete(url);
  const reading = known ?? fetchAll(url, tell);
  if (!known) reading.catch(() => files.delete(url));
  files.set(url, reading);
  for (const old of [...files.keys()].slice(0, -2)) files.delete(old);
  return reading;
}

async function mesh({ url, format, plate }: Source, alive: () => void): Promise<Mesh> {
  const found = read(await open(url), format, plate, { tell: alive });
  alive();
  if (!found.positions.length) throw new Error('nothing to show');
  checked(found.positions);
  return found;
}

/** A light copy, ready to be drawn. */
function spread({ points, corners, palette, colors, shape }: Light): Loaded {
  const positions = new Float32Array(corners.length * 3);
  for (let i = 0; i < corners.length; i += 1) {
    const from = (corners[i] as number) * 3;
    positions[i * 3] = points[from] as number;
    positions[i * 3 + 1] = points[from + 1] as number;
    positions[i * 3 + 2] = points[from + 2] as number;
  }
  checked(positions);
  return {
    positions,
    normals: normalsOf(positions),
    colors: colors && palettedLights(colors, palette),
    color: palette.length === 1 ? palette[0] : undefined,
    shape,
  };
}

async function load(source: Source, tell: Tell): Promise<Loaded> {
  if (source.light) {
    try {
      return spread(decode(await fetchAll(source.light, tell)));
    } catch {
      // The file itself always works.
    }
  }
  const bytes = await open(source.url, (share) => tell(share * NETWORK));
  const lightener = (await canLighten()) ? new Lightener() : undefined;
  const { positions, colors, color } = read(bytes, source.format, source.plate, {
    tell: (share) => tell(NETWORK + share * (1 - NETWORK)),
    take: lightener && ((pieces, codes) => lightener.take(pieces, codes)),
  });
  const large = bytes.length > LARGE || positions.length / 9 > MANY;
  if (lightener && (lightener.taken || large)) {
    if (positions.length) lightener.take(positions, codesOf(positions.length / 9, colors, color));
    const light = lightener.done();
    if (light) return { ...spread(light), light: encode(light) };
  }
  if (!positions.length) throw new Error('nothing to show');
  checked(positions);
  const centred = move(positions, centring(boundsOf(positions)));
  return {
    positions: centred,
    normals: normalsOf(centred),
    colors: colors && lightsOf(colors),
    color,
    shape: measure(centred),
  };
}

/** Colours as the lightener takes them. */
function codesOf(count: number, colors?: Uint8Array, color?: string): Uint32Array | undefined {
  if (!colors) return color ? new Uint32Array(count).fill(parseInt(color.slice(1), 16) + 1) : undefined;
  const at = (i: number) => colors[i] as number;
  return Uint32Array.from({ length: count }, (_, i) => ((at(i * 3) << 16) | (at(i * 3 + 1) << 8) | at(i * 3 + 2)) + 1);
}

export async function answer(
  question: Question, tell: (share: number) => void = () => undefined,
): Promise<Loaded | Compared> {
  if (question.kind === 'load') return load(question.source, tell);
  const alive = () => tell(0);
  // Both on their way at once. Whole: a light copy differs a little everywhere.
  open(question.previous.url).catch(() => undefined);
  const now = await mesh(question.source, alive);
  // Each one as it lies: the new version may have been exported the right way up.
  const raw = turnPositions(now.positions, question.source.side);
  const middle = centring(boundsOf(raw));
  const positions = move(raw, middle);
  const then = await mesh(question.previous, alive);
  const previous = turnPositions(then.positions, question.previous.side);
  const codes = [now, then].map((one) => codesOf(one.positions.length / 9, one.colors, one.color));
  const { current, gone, ...rest } = compare(positions, move(previous, middle), tell, [codes[0], codes[1]]);
  return {
    ...rest,
    marks: current.outside,
    current: { positions: current.positions, normals: normalsOf(current.positions) },
    gone: { positions: gone, normals: normalsOf(gone) },
  };
}
