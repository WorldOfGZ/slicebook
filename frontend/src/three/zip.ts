import { Inflate } from 'fflate';

/**
 * Reads a ZIP one file at a time, and one piece at a time. A slicer packs a hundred megabytes of
 * text in ten: a phone has no room for all of it at once.
 */
interface Entry {
  start: number;
  packed: number;
  /** Once unpacked. */
  size: number;
  method: number;
}

const [END, LISTED] = [0x06054b50, 0x02014b50];
/** Bytes of the archive given at once to what unpacks them. */
const PIECE = 128 * 1024;
/** The most that is held whole, once unpacked: as on the server (metadata/threemf.py). */
const SMALL = 64 * 1024 ** 2;

export class Zip {
  private readonly entries = new Map<string, Entry>();
  private readonly view: DataView;

  constructor(private readonly bytes: Uint8Array) {
    this.view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    // The list of the files is at the end, before a comment that may be there.
    let at = bytes.length - 22;
    const lowest = Math.max(0, at - 65_535);
    while (at >= lowest && this.view.getUint32(at, true) !== END) at -= 1;
    if (at < lowest) throw new Error('not a zip');
    const count = this.view.getUint16(at + 10, true);
    at = this.view.getUint32(at + 16, true);
    const decoder = new TextDecoder();
    let packed = 0;
    for (let i = 0; i < count; i += 1) {
      if (this.view.getUint32(at, true) !== LISTED) throw new Error('damaged zip');
      const [name, extra, comment] = [28, 30, 32].map((k) => this.view.getUint16(at + k, true)) as [number, number, number];
      this.entries.set(decoder.decode(bytes.subarray(at + 46, at + 46 + name)), {
        method: this.view.getUint16(at + 10, true),
        packed: this.view.getUint32(at + 20, true),
        size: this.view.getUint32(at + 24, true),
        start: this.view.getUint32(at + 42, true),
      });
      // Files that share their bytes would be a hundred times what the archive weighs.
      packed += this.view.getUint32(at + 20, true);
      if (packed > bytes.length) throw new Error('damaged zip');
      at += 46 + name + extra + comment;
    }
  }

  get names(): string[] {
    return [...this.entries.keys()];
  }

  /** Once unpacked, as the archive says. 0 for a file that is not there. */
  sizeOf(name: string): number {
    return this.entries.get(name)?.size ?? 0;
  }

  /** Give a file, piece after piece. Nothing for one that is not there. */
  read(name: string, take: (piece: Uint8Array) => void): void {
    const entry = this.entries.get(name);
    if (!entry) return;
    const from = entry.start + 30 + this.view.getUint16(entry.start + 26, true) + this.view.getUint16(entry.start + 28, true);
    const content = this.bytes.subarray(from, from + entry.packed);
    if (entry.method === 0) {
      if (content.length > entry.size) throw new Error('larger than it says');
      if (content.length) take(content);
      return;
    }
    if (entry.method !== 8) throw new Error('unknown compression');
    let given = 0;
    const inflate = new Inflate((piece) => {
      given += piece.length;
      // An archive that lies about its size would fill the memory.
      if (given > entry.size) throw new Error('larger than it says');
      if (piece.length) take(piece);
    });
    for (let at = 0; at < content.length; at += PIECE) {
      inflate.push(content.subarray(at, at + PIECE), at + PIECE >= content.length);
      // What may follow is not part of the file.
      if (given === entry.size) break;
    }
  }

  /** A whole file, for the small ones. */
  all(name: string): Uint8Array {
    if (this.sizeOf(name) > SMALL) throw new Error('too large once unpacked');
    const pieces: Uint8Array[] = [];
    this.read(name, (piece) => pieces.push(piece.slice()));
    return join(pieces);
  }
}

export function join(pieces: readonly Uint8Array[]): Uint8Array<ArrayBuffer> {
  const whole = new Uint8Array(pieces.reduce((sum, { length }) => sum + length, 0));
  let at = 0;
  for (const piece of pieces) {
    whole.set(piece, at);
    at += piece.length;
  }
  return whole;
}
