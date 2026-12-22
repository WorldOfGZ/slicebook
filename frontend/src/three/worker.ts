import { compare } from './compare';
import { boundsOf, centring, measure, type Mesh, move, type Shape } from './mesh';
import { type Format, read } from './read';
import { lightsOf, normalsOf, type Surface } from './surface';

export interface Source {
  url: string;
  format: Format;
  plate?: number;
}
export interface Loaded extends Surface {
  shape: Shape;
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
}
export type Question =
  | { kind: 'load'; source: Source }
  | { kind: 'compare'; source: Source; previous: Source };

const files = new Map<string, Promise<Uint8Array<ArrayBuffer>>>();

/** The last files stay in memory: another plate, or a comparison, must not send them again. */
function open(url: string): Promise<Uint8Array<ArrayBuffer>> {
  const known = files.get(url);
  files.delete(url);
  const reading =
    known ??
    (async () => {
      const answer = await fetch(url);
      if (!answer.ok) throw new Error(`answer ${answer.status}`);
      return new Uint8Array(await answer.arrayBuffer());
    })();
  if (!known) reading.catch(() => files.delete(url));
  files.set(url, reading);
  for (const old of [...files.keys()].slice(0, -2)) files.delete(old);
  return reading;
}

async function mesh({ url, format, plate }: Source): Promise<Mesh> {
  const found = read(await open(url), format, plate);
  if (!found.positions.length) throw new Error('nothing to show');
  return found;
}

export async function answer(
  question: Question, tell: (share: number) => void = () => undefined,
): Promise<Loaded | Compared> {
  // Both on their way at once.
  if (question.kind === 'compare') open(question.previous.url).catch(() => undefined);
  const { positions: raw, colors, color } = await mesh(question.source);
  const middle = centring(boundsOf(raw));
  const positions = move(raw, middle);
  if (question.kind === 'load') {
    return {
      positions,
      normals: normalsOf(positions),
      colors: colors && lightsOf(colors),
      color,
      shape: measure(positions),
    };
  }
  const previous = await mesh(question.previous);
  const { current, gone, ...rest } = compare(
    positions, move(previous.positions, middle), tell,
  );
  return {
    ...rest,
    marks: current.outside,
    current: { positions: current.positions, normals: normalsOf(current.positions) },
    gone: { positions: gone, normals: normalsOf(gone) },
  };
}
