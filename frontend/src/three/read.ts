import type { Mesh } from './mesh';
import { readObj } from './obj';
import { readStl } from './stl';
import { type Reading, readThreeMf } from './threemf';

export type Format = 'stl' | 'obj' | '3mf';

/** Beyond this size, in bytes, a file only comes once someone asks: on a phone, it could cost money. */
export const HEAVY = 60_000_000;

/** The format of a file that can be shown, from its name. */
export function formatOf(name: string): Format | undefined {
  const [, extension] = /\.(stl|obj|3mf)$/i.exec(name) ?? [];
  // A sliced 3MF holds movements, not a shape.
  if (!extension || /\.gcode\.3mf$/i.test(name)) return undefined;
  return extension.toLowerCase() as Format;
}

export function read(
  bytes: Uint8Array<ArrayBuffer>, format: Format, plate?: number, reading?: Reading,
): Mesh {
  if (format === 'stl') return readStl(bytes);
  if (format === 'obj') return readObj(bytes);
  return readThreeMf(bytes, plate, reading);
}
