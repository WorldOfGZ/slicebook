import type { Mesh } from './mesh';
import { Numbers } from './numbers';

/** Read the shape of an OBJ. Its materials are in another file, which nobody sends. */
export function readObj(bytes: Uint8Array): Mesh {
  const vertices: number[][] = [];
  const numbers = new Numbers();
  for (const line of new TextDecoder().decode(bytes).split('\n')) {
    const [kind, ...parts] = line.trim().split(/\s+/);
    if (kind === 'v') vertices.push(parts.slice(0, 3).map(Number));
    if (kind !== 'f') continue;
    // "f 1/2/3 ...", counted from 1, or from the end when negative.
    const corners = parts.map((part) => {
      const index = parseInt(part, 10);
      return vertices[index < 0 ? vertices.length + index : index - 1];
    });
    const [first] = corners;
    for (let i = 1; i + 1 < corners.length; i += 1) {
      const [second, third] = [corners[i], corners[i + 1]];
      if (first && second && third) numbers.push(...first, ...second, ...third);
    }
  }
  return { positions: numbers.done() };
}
