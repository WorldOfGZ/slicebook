import type { Mesh } from './mesh';
import { Numbers } from './numbers';

const HEADER = 84;
const TRIANGLE = 50;

/** Read an STL, binary or written as text. */
export function readStl(bytes: Uint8Array<ArrayBuffer>): Mesh {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const count = bytes.length >= HEADER ? view.getUint32(HEADER - 4, true) : 0;
  // Some binary files also start with "solid": the size tells them apart.
  if (count > 0 && bytes.length >= HEADER + count * TRIANGLE) return binary(view, count);
  return text(new TextDecoder().decode(bytes));
}

function binary(view: DataView, count: number): Mesh {
  const positions = new Float32Array(count * 9);
  for (let triangle = 0; triangle < count; triangle += 1) {
    // After the normal, which is worked out again.
    const start = HEADER + triangle * TRIANGLE + 12;
    for (let i = 0; i < 9; i += 1) {
      positions[triangle * 9 + i] = view.getFloat32(start + i * 4, true);
    }
  }
  return { positions };
}

function text(content: string): Mesh {
  const numbers = new Numbers();
  for (const [, x, y, z] of content.matchAll(/vertex\s+(\S+)\s+(\S+)\s+(\S+)/g)) {
    numbers.push(Number(x), Number(y), Number(z));
  }
  return { positions: numbers.done() };
}
