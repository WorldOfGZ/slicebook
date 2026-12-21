import { BufferAttribute, BufferGeometry } from 'three';
import { toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js';

import { compare } from './compare';
import { boundsOf, centring, measure, type Mesh, move, type Shape } from './mesh';
import { type Format, read } from './read';

export interface Source {
  url: string;
  format: Format;
  plate?: number;
}
/** Ready to be drawn. */
export interface Surface {
  positions: Float32Array;
  normals: Float32Array;
  /** Three bytes for each corner. */
  colors?: Uint8Array;
}
export interface Loaded extends Surface {
  shape: Shape;
  /** The colour that the file gives to the whole object. */
  color?: string;
}
export interface Compared {
  /** Corners that belong to added matter, one byte each. */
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

/** Angle beyond which an edge is sharp. */
const CREASE = 0.42;
/** Smoothing more triangles than this takes too long: they are small enough to look smooth. */
const SMOOTH = 600_000;

const meshes = new Map<string, Promise<Mesh>>();

/** The last files read stay in memory: comparing them must not send them again. */
function mesh(source: Source): Promise<Mesh> {
  const key = `${source.url}#${source.plate ?? ''}`;
  const known = meshes.get(key);
  if (known) return known;
  const reading = (async () => {
    const answer = await fetch(source.url);
    if (!answer.ok) throw new Error(`answer ${answer.status}`);
    const found = read(new Uint8Array(await answer.arrayBuffer()), source.format, source.plate);
    if (!found.positions.length) throw new Error('nothing to show');
    return found;
  })();
  reading.catch(() => meshes.delete(key));
  meshes.set(key, reading);
  for (const old of [...meshes.keys()].slice(0, -2)) meshes.delete(old);
  return reading;
}

function normalsOf(positions: Float32Array): Float32Array {
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new BufferAttribute(positions, 3));
  if (positions.length / 9 <= SMOOTH) {
    return toCreasedNormals(geometry, CREASE).getAttribute('normal').array as Float32Array;
  }
  geometry.computeVertexNormals();
  return geometry.getAttribute('normal').array as Float32Array;
}

function perCorner(values: Uint8Array, size: number): Uint8Array {
  const spread = new Uint8Array(values.length * 3);
  for (let i = 0; i < values.length; i += size) {
    for (let corner = 0; corner < 3; corner += 1) {
      spread.set(values.subarray(i, i + size), i * 3 + corner * size);
    }
  }
  return spread;
}

export async function answer(
  question: Question, tell: (share: number) => void = () => undefined,
): Promise<Loaded | Compared> {
  const { positions: raw, colors, color } = await mesh(question.source);
  const middle = centring(boundsOf(raw));
  const positions = move(raw, middle);
  if (question.kind === 'load') {
    return {
      positions,
      normals: normalsOf(positions),
      colors: colors && perCorner(colors, 3),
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
    marks: perCorner(current.outside, 1),
    current: { positions: current.positions, normals: normalsOf(current.positions) },
    gone: { positions: gone, normals: normalsOf(gone) },
  };
}
