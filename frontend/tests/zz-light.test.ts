import { readFileSync, readdirSync } from 'node:fs';
import { gzipSync } from 'fflate';
import { test } from 'vitest';
import { readThreeMf } from '../src/three/threemf';
const D = process.env.PERF as string;
const say = (...a: unknown[]) => process.stderr.write(a.join(' ') + '\n');
test('light', async () => {
  const { MeshoptSimplifier: S, MeshoptEncoder: E } = (await import(/* @vite-ignore */ process.env.MOPT as string)) as any;
  await S.ready; await E.ready;
  for (const f of readdirSync(D).filter((n) => /U1|Mars|1a_grille_avant_M/.test(n))) {
    const bytes = new Uint8Array(readFileSync(`${D}/${f}`));
    for (const plate of /U1/.test(f) ? [1, 4] : [undefined]) {
      const m = readThreeMf(bytes, plate); const tri = m.positions.length / 9;
      let t = performance.now();
      const remap: Uint32Array = S.generatePositionRemap(m.positions, 3); // first index of same position
      const groups = new Map<number, number[]>();
      for (let i = 0; i < tri; i++) { const c = m.colors ? (m.colors[i*3]! << 16) | (m.colors[i*3+1]! << 8) | m.colors[i*3+2]! : 0; let g = groups.get(c); if (!g) groups.set(c, (g = [])); const [a,b,d] = [remap[i*3]!, remap[i*3+1]!, remap[i*3+2]!]; if (a!==b&&b!==d&&a!==d) g.push(a, b, d); }
      say(f.slice(0, 34), plate, 'tri', tri, 'colors', groups.size, 'weld', Math.round(performance.now() - t));
      for (const err of [0.005, 0.01, 0.02, 0.05]) {
        t = performance.now(); let left = 0; const parts: Uint32Array[] = [];
        for (const g of groups.values()) { const [r] = S.simplify(new Uint32Array(g), m.positions, 3, 0, err, ['LockBorder', 'ErrorAbsolute', 'Sparse']); left += r.length / 3; parts.push(r); }
        const ms = Math.round(performance.now() - t);
        const idx = new Uint32Array(left * 3); let o = 0; for (const p of parts) { idx.set(p, o); o += p.length; }
        const [map, count] = E.reorderMesh(idx, true, true);
        const q = new Uint16Array(count * 4); for (let v = 0; v < map.length; v++) if (map[v] !== 0xffffffff) for (let k = 0; k < 3; k++) q[map[v]! * 4 + k] = (m.positions[v * 3 + k]! + 300) * 100;
        const raw = q.byteLength + idx.byteLength; const gz = gzipSync(new Uint8Array(q.buffer)).length + gzipSync(new Uint8Array(idx.buffer)).length;
        const ve = E.encodeVertexBuffer(new Uint8Array(q.buffer), count, 8), ie = E.encodeIndexBuffer(new Uint8Array(idx.buffer), idx.length, 4);
        say('   err', err, 'left', left, 'vertices', count, ms, 'ms; raw', Math.round(raw / 1e3), 'gz', Math.round(gz / 1e3), 'meshopt', Math.round((ve.length + ie.length) / 1e3), 'meshopt+gz', Math.round((gzipSync(ve).length + gzipSync(ie).length) / 1e3), 'kB');
      }
    }
  }
}, 600000);
