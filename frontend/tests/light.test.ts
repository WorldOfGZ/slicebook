import { Inflate, strToU8, zipSync } from 'fflate';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { decode, encode, type Light } from '@/three/light';
import { canLighten, Lightener } from '@/three/lighten';
import { answer, type Loaded } from '@/three/worker';
import { Zip } from '@/three/zip';

/** A square sheet of small squares, bumpy when asked, as triangles. */
function sheet(side: number, height: (x: number, y: number) => number = () => 0, step = 1): number[] {
  const at = (x: number, y: number) => [x * step, y * step, height(x, y)];
  const triangles: number[] = [];
  for (let x = 0; x < side; x += 1) {
    for (let y = 0; y < side; y += 1) {
      triangles.push(...at(x, y), ...at(x + 1, y), ...at(x + 1, y + 1), ...at(x, y), ...at(x + 1, y + 1), ...at(x, y + 1));
    }
  }
  return triangles;
}

describe('a light copy', () => {
  const light: Light = {
    points: new Float32Array([-5, -5, 0, 5, -5, 0, 5, 5, 0, -5, 5, 20]),
    corners: new Uint32Array([0, 1, 2, 0, 2, 3]),
    palette: ['#ff0000', '#0a0b0c'],
    colors: new Uint8Array([1, 0]),
    shape: { x: 10, y: 10, z: 20, volume: 1234.5 },
  };

  it('comes back as it was', () => {
    const back = decode(encode(light));
    expect([...back.corners]).toEqual([...light.corners]);
    expect(back.palette).toEqual(light.palette);
    expect([...(back.colors ?? [])]).toEqual([1, 0]);
    expect(back.shape).toEqual(light.shape);
    for (const [i, value] of back.points.entries()) expect(value).toBeCloseTo(light.points[i] as number, 2);
  });

  it('may have a single colour, or none, and any number of points', () => {
    for (const palette of [[], ['#112233']]) {
      const one = { ...light, points: light.points.slice(0, 9), corners: new Uint32Array([0, 1, 2]), palette, colors: undefined };
      const back = decode(encode(one));
      expect(back.palette).toEqual(palette);
      expect(back.colors).toBeUndefined();
      expect([...back.corners]).toEqual([0, 1, 2]);
    }
  });

  it('is refused when it is damaged', () => {
    const copy = encode(light);
    expect(() => decode(copy.slice(0, 30))).toThrow();
    expect(() => decode(encode({ ...light, corners: new Uint32Array() }).slice(4))).toThrow();
  });
});

describe('making one', () => {
  it('keeps what one sees with far fewer triangles', async () => {
    expect(await canLighten()).toBe(true);
    const lightener = new Lightener();
    // Half flat, half with a bump that has to stay.
    lightener.take(new Float32Array(sheet(60, (x, y) => (x > 30 && y > 30 ? 4 : 0))));
    const copy = lightener.done();
    expect(lightener.taken).toBe(7200);
    expect(copy?.corners.length).toBeLessThan(7200 * 3 * 0.2);
    expect(copy?.shape).toMatchObject({ x: 60, y: 60, z: 4 });
    expect(copy?.palette).toEqual([]);
    const heights = [...(copy?.points ?? [])].filter((_, i) => i % 3 === 2);
    expect([Math.min(...heights), Math.max(...heights)]).toEqual([0, 4]);
  });

  it('goes further with an object that no phone could draw', () => {
    // Rough everywhere, so that nothing can go without moving the surface.
    const rough = new Float32Array(sheet(450, (x, y) => ((x * 7 + y * 13) % 5) / 10));
    const lightener = new Lightener();
    const colors = Uint32Array.from({ length: rough.length / 9 }, (_, i) => (i < 200_000 ? 0xff0000 + 1 : 0));
    lightener.take(rough, colors);
    expect(lightener.taken).toBe(405_000);
    const copy = lightener.done();
    expect(copy?.corners.length).toBeGreaterThan(0);
    expect(copy?.corners.length).toBeLessThanOrEqual(400_000 * 3);
    expect(copy?.palette).toHaveLength(2);
    expect(copy?.colors).toHaveLength((copy?.corners.length ?? 0) / 3);
    expect(copy?.shape).toMatchObject({ x: 450, y: 450 });
  });

  it('puts pieces together, with their colours', () => {
    const lightener = new Lightener();
    const piece = new Float32Array(sheet(4));
    lightener.take(piece, new Uint32Array(32).fill(0xff0000 + 1));
    lightener.take(piece.map((value, i) => (i % 3 === 0 ? value + 10 : value)), new Uint32Array(32));
    const copy = lightener.done();
    expect(copy?.palette).toEqual(['#ff0000', '#b0b7b9']);
    expect(copy?.colors).toHaveLength((copy?.corners.length ?? 0) / 3);
    expect(copy?.shape).toMatchObject({ x: 14, y: 4 });
  });
});

describe('a large file', () => {
  afterEach(() => vi.unstubAllGlobals());

  const model = (name: string, positions: number[]) => {
    const vertices = positions.flatMap((_, i) =>
      i % 3 ? [] : [`<vertex x="${positions[i]}" y="${positions[i + 1]}" z="${positions[i + 2]}"/>`]);
    const triangles = vertices.flatMap((_, i) => (i % 3 ? [] : [`<triangle v1="${i}" v2="${i + 1}" v3="${i + 2}"/>`]));
    return `<model><!-- ${name} --><resources><object id="1"><mesh><vertices>${vertices.join('')}</vertices><triangles>${triangles.join('')}</triangles></mesh></object></resources><build><item objectid="1"/></build></model>`;
  };

  it('gets a light copy, which is used the next time', async () => {
    // Beyond 200 000 triangles, they are handed over in several times.
    const bytes = zipSync({ '3D/3dmodel.model': strToU8(model('sheet', sheet(330, (x) => (x % 50 ? 0 : 1)))) });
    let copy: Uint8Array | undefined;
    const fetch = vi.fn(async (url: string) => {
      const body = url === '/light' ? copy : bytes;
      return new Response(body?.slice(), { headers: { 'content-length': String(body?.length) } });
    });
    vi.stubGlobal('fetch', fetch);
    const tell = vi.fn();
    const source = { url: '/sheet', format: '3mf' as const };
    const first = (await answer({ kind: 'load', source }, tell)) as Loaded;
    copy = first.light;
    expect(copy?.length).toBeLessThan(bytes.length / 10);
    expect(first.shape).toMatchObject({ x: 330, y: 330, z: 1 });
    expect(first.positions.length).toBeLessThan(330 * 330 * 18 * 0.5);
    const shares = tell.mock.calls.map(([share]) => share as number);
    expect(shares).toEqual([...shares].sort((a, b) => a - b));
    expect(shares.at(-1)).toBeCloseTo(1);

    fetch.mockClear();
    const again = (await answer({ kind: 'load', source: { ...source, light: '/light' } })) as Loaded;
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(again.positions).toHaveLength(first.positions.length);
    expect(again.light).toBeUndefined();
    // A copy that does not work is not the end: the file is still there.
    copy = new Uint8Array([1, 2, 3]);
    const without = (await answer({ kind: 'load', source: { ...source, light: '/light' } })) as Loaded;
    expect(without.shape).toEqual(first.shape);
    // Hundreds of thousands of triangles, three times, while the coverage is measured.
  }, 60_000);

  it('is refused when the network cuts it short', async () => {
    vi.stubGlobal('fetch', async () => new Response('short', { headers: { 'content-length': '99' } }));
    await expect(answer({ kind: 'load', source: { url: '/cut', format: 'stl' } })).rejects.toThrow('cut short');
  });
});

describe('an archive', () => {
  it('gives each file in pieces', () => {
    const long = 'a long text '.repeat(50_000);
    const zip = new Zip(zipSync({ 'a.txt': strToU8(long), 'b.txt': [strToU8('stored'), { level: 0 }], 'c.txt': new Uint8Array() }));
    expect(zip.names).toEqual(['a.txt', 'b.txt', 'c.txt']);
    expect(new TextDecoder().decode(zip.all('a.txt'))).toBe(long);
    expect(new TextDecoder().decode(zip.all('b.txt'))).toBe('stored');
    expect([zip.sizeOf('a.txt'), zip.sizeOf('none'), zip.all('none').length, zip.all('c.txt').length]).toEqual([long.length, 0, 0, 0]);
  });

  it('is not trusted', () => {
    expect(() => new Zip(strToU8('not an archive, just some text'))).toThrow('not a zip');
    const packed = zipSync({ 'a.txt': strToU8('x'.repeat(5000)) });
    // It says 10 bytes, and holds 5000.
    const view = new DataView(packed.buffer);
    for (let at = 0; at < packed.length - 4; at += 1) {
      if (view.getUint32(at, true) === 0x02014b50) view.setUint32(at + 24, 10, true);
    }
    expect(() => new Zip(packed).all('a.txt')).toThrow('larger than it says');
  });

  /** Change what the list at the end says of each file. */
  const lie = (packed: Uint8Array, change: (view: DataView, at: number) => void) => {
    const view = new DataView(packed.buffer);
    for (let at = 0; at < packed.length - 4; at += 1) if (view.getUint32(at, true) === 0x02014b50) change(view, at);
    return packed;
  };

  it('cannot hide the size of a file that is not packed', () => {
    const packed = zipSync({ 'a.txt': [strToU8('x'.repeat(5000)), { level: 0 }] });
    lie(packed, (view, at) => view.setUint32(at + 24, 0, true));
    expect(() => new Zip(packed).all('a.txt')).toThrow('larger than it says');
  });

  it('cannot give the same bytes under many names', () => {
    const files = Object.fromEntries(Array.from({ length: 50 }, (_, at) => [`${at}.txt`, strToU8('some text')]));
    const packed = lie(zipSync(files), (view, at) => {
      view.setUint32(at + 20, 1500, true);
      view.setUint32(at + 42, 0, true);
    });
    expect(() => new Zip(packed)).toThrow('damaged zip');
  });

  it('is read up to the end of a file, and not of what follows it', () => {
    const packed = zipSync({ 'a.txt': strToU8('text'), 'z.bin': [new Uint8Array(3_000_000), { level: 0 }] });
    // The first one takes the bytes of the second one too, and that one none.
    lie(packed, (view, at) => view.setUint32(at + 20, packed[at + 46] === 97 ? 2_900_000 : 0, true));
    const read = vi.spyOn(Inflate.prototype, 'push');
    expect(new TextDecoder().decode(new Zip(packed).all('a.txt'))).toBe('text');
    expect(read).toHaveBeenCalledTimes(1);
  });
});
