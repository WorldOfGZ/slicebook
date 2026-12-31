import { strToU8, zipSync } from 'fflate';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { compare } from '@/three/compare';
import { gridUnder } from '@/three/grid';
import { boundsOf, centring, measure, move } from '@/three/mesh';
import { readObj } from '@/three/obj';
import { unpaint } from '@/three/paint';
import { formatOf, read } from '@/three/read';
import { Refused } from '@/three/refused';
import { readStl } from '@/three/stl';
import { lightsOf, normalsOf, paint } from '@/three/surface';
import { readThreeMf } from '@/three/threemf';
import { nextSide, turnObject } from '@/three/turn';
import { answer, type Compared, type Loaded } from '@/three/worker';

type Size = [number, number, number];

/** The twelve triangles of a box, from one corner. */
function box([x, y, z]: Size, [ox, oy, oz]: Size = [0, 0, 0]): number[] {
  const corner = (i: number) => [ox + (i & 1 ? x : 0), oy + (i & 2 ? y : 0), oz + (i & 4 ? z : 0)];
  const faces = [
    [0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5],
  ];
  return faces.flatMap(([a = 0, b = 0, c = 0, d = 0]) => [a, b, c, a, c, d].flatMap(corner));
}

function binaryStl(positions: number[], header = ''): Uint8Array<ArrayBuffer> {
  const count = positions.length / 9;
  const bytes = new Uint8Array(84 + count * 50);
  bytes.set(strToU8(header));
  const view = new DataView(bytes.buffer);
  view.setUint32(80, count, true);
  for (const [i, value] of positions.entries()) {
    view.setFloat32(84 + Math.floor(i / 9) * 50 + 12 + (i % 9) * 4, value, true);
  }
  return bytes;
}

const rounded = (positions: Float32Array) => [...positions].map((value) => Math.round(value * 100) / 100);

describe('an object lying on another side', () => {
  const objectOf = (numbers: number[]): Loaded => {
    const raw = new Float32Array(numbers);
    const positions = move(raw, centring(boundsOf(raw)));
    return { positions, normals: normalsOf(positions), shape: measure(positions) };
  };
  /** A mat as SolidWorks draws it: 60 wide, 16 deep, and its 7 mm along Y. */
  const mat = objectOf([...box([60, 7, 16]), ...box([5, 2, 5], [0, 7, 0])]);

  it.each([0, 1, 2, 3, 4, 5])('is turned, and never seen in a mirror: side %i', (side) => {
    const before = mat.positions.slice();
    const turned = turnObject(mat, side);
    const { min, max } = boundsOf(turned.positions);
    // In the middle of the plate, and on it.
    expect(min[2]).toBeCloseTo(0);
    expect(min[0]).toBeCloseTo(-max[0]);
    expect(min[1]).toBeCloseTo(-max[1]);
    const measured = measure(turned.positions);
    for (const size of ['x', 'y', 'z', 'volume'] as const) expect(turned.shape[size]).toBeCloseTo(measured[size], 3);
    // In a mirror, the outside would be the inside: normals would point the other way.
    const [given, wanted] = [turned.normals, normalsOf(turned.positions)];
    for (const [i, value] of wanted.entries()) if (i % 4 < 3) expect(Math.abs((given[i] as number) - value)).toBeLessThan(3);
    // What is kept for the next time did not move.
    expect(mat.positions).toEqual(before);
  });

  it('goes down at the first click when Y was up', () => {
    const { shape, positions } = turnObject(mat, nextSide(0));
    expect([shape.x, shape.y, shape.z]).toEqual([60, 16, 9]);
    // What stood on the mat is on top, and not underneath: 5 mm wide up there, and 60 on the plate.
    const wide = (height: number) => {
      const at = [...positions].filter((_, i) => i % 3 === 0 && Math.abs((positions[i + 2] as number) - height) < 0.01);
      return Math.round(Math.max(...at) - Math.min(...at));
    };
    expect([wide(9), wide(0)]).toEqual([5, 60]);
    // Each click gives another side, then it starts again.
    const sides = [0, 1, 2, 3, 4].reduce((all) => [...all, nextSide(all.at(-1) ?? 0)], [0]);
    expect(sides).toEqual([0, 1, 2, 3, 4, 5]);
    expect(nextSide(5)).toBe(0);
    expect(new Set(sides.map((side) => turnObject(mat, side).positions.join())).size).toBe(6);
    // One that this page does not know is shown as in the file.
    expect(turnObject(mat, 9)).toBe(mat);
  });

  it('is compared as it lies, when the next version was exported the right way up', async () => {
    const fetch = vi.fn(async (url: string) => {
      // The same mat with Y up, then with Z up and a little higher.
      const [standing, lying] = [box([60, 7, 16]), box([60, 16, 8])];
      return new Response(binaryStl(url === '/standing' ? standing : lying));
    });
    vi.stubGlobal('fetch', fetch);
    const [previous, source] = [{ url: '/standing', format: 'stl' as const, side: 1 }, { url: '/lying', format: 'stl' as const, side: 0 }];
    const found = (await answer({ kind: 'compare', source, previous })) as Compared;
    expect(found.before).toMatchObject({ x: 60, y: 16, z: 7 });
    expect(found.added).toBeCloseTo(60 * 16, -2);
    expect(found.removed).toBeLessThan(10);
    vi.unstubAllGlobals();
  });
});

describe('meshes', () => {
  it('are measured in mm', () => {
    const positions = new Float32Array(box([10, 20, 30], [100, 100, 5]));
    expect(measure(positions)).toEqual({ x: 10, y: 20, z: 30, volume: expect.closeTo(6000, 1) });
    const moved = boundsOf(move(positions, centring(boundsOf(positions))));
    expect(moved).toEqual({ min: [-5, -10, 0], max: [5, 10, 30] });
  });

  it('come from an STL, binary or not', () => {
    const cube = box([1, 2, 3]);
    // The header of some binary files starts like a text.
    expect([...readStl(binaryStl(cube, 'solid cube')).positions]).toEqual(cube);
    const lines = cube.flatMap((_, i) => (i % 3 ? [] : [`vertex ${cube.slice(i, i + 3).join(' ')}`]));
    const text = strToU8(`solid cube\n${lines.join('\n')}\nendsolid`) as Uint8Array<ArrayBuffer>;
    expect([...readStl(text).positions]).toEqual(cube);
  });

  it('come from an OBJ, whatever the number of sides', () => {
    const text = 'v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nvn 0 0 1\nf 1/1/1 2/2/1 3/3/1 4/4/1\nf -4 -3 -2\nf 9 9 9\n';
    const { positions } = readObj(strToU8(text));
    expect([...positions]).toEqual([
      0, 0, 0, 1, 0, 0, 1, 1, 0,
      0, 0, 0, 1, 1, 0, 0, 1, 0,
      0, 0, 0, 1, 0, 0, 1, 1, 0,
    ]);
  });

  it('are only read when they hold a shape', () => {
    expect(['a.STL', 'a.obj', 'a.3mf', 'a.gcode.3mf', 'a.step'].map(formatOf)).toEqual([
      'stl', 'obj', '3mf', undefined, undefined,
    ]);
  });
});

describe('painted colours', () => {
  const corners = [[0, 0, 0], [4, 0, 0], [0, 4, 0]] as const;
  const pieces = (code: string) => {
    const found: [number, number][] = [];
    unpaint(code, corners, (a, b, c, filament) => {
      const area = Math.abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2;
      found.push([filament, area]);
    });
    return found;
  };

  it('cover a whole triangle', () => {
    expect(pieces('4')).toEqual([[1, 8]]);
    expect(pieces('8')).toEqual([[2, 8]]);
    // From the third filament on, the number is in the next digit, which comes before.
    expect(pieces('0C')).toEqual([[3, 8]]);
    expect(pieces('2FC')).toEqual([[20, 8]]);
  });

  it('cut a triangle in two, three or four', () => {
    // Read backwards: the cut, then the last piece first.
    expect(pieces('481')).toEqual([[2, 4], [1, 4]]);
    expect(pieces('4802').map(([filament]) => filament)).toEqual([0, 2, 1]);
    expect(pieces('48403')).toEqual([[0, 2], [1, 2], [2, 2], [1, 2]]);
    const total = pieces('484803'.replace('0', '4801')).reduce((sum, [, area]) => sum + area, 0);
    expect(total).toBeCloseTo(8);
  });

  it('are refused when they are cut short, or never end', () => {
    expect(() => pieces('3')).toThrow('cut short');
    expect(() => pieces('1'.repeat(60))).toThrow('too deep');
  });
});

describe('the plate under an object', () => {
  const reachOf = (points: Float32Array) => Math.max(...points);

  it('has a line every centimetre', () => {
    const points = gridUnder(20);
    // From -50 to 50, both ways.
    expect([points.length, reachOf(points)]).toEqual([11 * 12, 50]);
    expect([...points.slice(12, 18)]).toEqual([-40, -50, 0, -40, 50, 0]);
  });

  it('never has more than a screen shows, however large the object is', () => {
    for (const radius of [0, 1000, 1e6, 1e20, 3e38]) {
      const points = gridUnder(radius);
      expect(points.length).toBeLessThanOrEqual(401 * 12);
      if (radius < 1e30) expect(reachOf(points)).toBeGreaterThanOrEqual(radius);
    }
    expect(gridUnder(NaN)).toHaveLength(0);
  });
});

describe('a file that was made to keep a browser busy', () => {
  const load = (bytes: Uint8Array<ArrayBuffer>, format: 'stl' | 'obj' | '3mf') => {
    vi.stubGlobal('fetch', async () => new Response(bytes));
    return answer({ kind: 'load', source: { url: `/${Math.random()}`, format } });
  };
  const pack = (files: Record<string, string>) =>
    zipSync(Object.fromEntries(Object.entries(files).map(([name, text]) => [name, strToU8(text)]))) as Uint8Array<ArrayBuffer>;
  const vertices = '<vertices><vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="0"/><vertex x="0" y="1" z="0"/></vertices>';
  const mesh = (more: string) => `<mesh>${vertices}<triangles><triangle v1="0" v2="1" v3="2" ${more}/></triangles></mesh>`;
  afterEach(() => vi.unstubAllGlobals());

  it('is not an object of a million kilometres', async () => {
    for (const far of [1e30, -1e12, NaN, Infinity]) {
      await expect(load(binaryStl([...box([1, 1, 1]), 0, 0, 0, far, 0, 0, 0, 1, 0]), 'stl')).rejects.toThrow(/not/);
    }
    // One coordinate that lacks would shift all the others.
    await expect(load(strToU8('v 0 0 0\nv 1 0\nv 0 1 0\nf 1 2 3\n') as Uint8Array<ArrayBuffer>, 'obj')).rejects.toThrow('not a number');
    // A map is drawn far from the origin, and is an object like another.
    const far = (await load(binaryStl(box([64, 64, 64], [4_500_000, 600_000, 0])), 'stl')) as Loaded;
    expect(far.shape.z).toBe(64);
  });

  it('does not stand for billions of triangles', () => {
    // Each object holds ten times the next one: a few lines for ten billion copies.
    const parts = (id: number) => `<component objectid="${id}"/>`.repeat(10);
    const nested = Array.from({ length: 10 }, (_, id) => `<object id="${id + 1}"><components>${parts(id)}</components></object>`);
    const model = `<model><resources><object id="0">${mesh('')}</object>${nested.join('')}</resources><build><item objectid="10"/></build></model>`;
    expect(() => readThreeMf(pack({ '3D/3dmodel.model': model }))).toThrow('too many triangles');
    // The same with parts that hold nothing.
    const empty = model.replace(mesh(''), '');
    expect(() => readThreeMf(pack({ '3D/3dmodel.model': empty }))).toThrow('too many triangles');
  }, 30_000);

  it('hands painted colours over as they are cut out', () => {
    // Cut in four, twelve times: four million pieces in a text of five.
    const cut = (depth: number): string => (depth ? cut(depth - 1).repeat(4) + '3' : '4');
    const model = `<model><resources><object id="1">${mesh(`paint_color="${cut(11)}"`)}</object></resources><build><item objectid="1"/></build></model>`;
    const taken: number[] = [];
    readThreeMf(pack({ '3D/3dmodel.model': model }), undefined, { take: (_, codes) => taken.push(codes.length) });
    expect(taken.reduce((sum, one) => sum + one, 0)).toBe(4 ** 11);
    expect(Math.max(...taken)).toBeLessThanOrEqual(2_000_000);
  }, 30_000);

  it('has tags that end, and settings of a normal size', () => {
    const endless = `<model a="${'x'.repeat(40 * 1024 ** 2)}`;
    expect(() => readThreeMf(pack({ '3D/3dmodel.model': endless }))).toThrow('a tag without an end');
    const heavy = { '3D/3dmodel.model': '<model/>', 'Metadata/model_settings.config': ' '.repeat(65 * 1024 ** 2) };
    expect(() => readThreeMf(pack(heavy))).toThrow('too large once unpacked');
  }, 30_000);
});

describe('3MF', () => {
  const vertices = '<vertices><vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="0"/><vertex x="0" y="1" z="0"/></vertices>';
  const solid = (id: string, triangle = '', more = '') =>
    `<object id="${id}" ${more}><mesh>${vertices}<triangles><triangle v1="0" v2="1" v3="2" ${triangle}/></triangles></mesh></object>`;
  const pack = (files: Record<string, string>) =>
    zipSync(Object.fromEntries(Object.entries(files).map(([name, text]) => [name, strToU8(text)])));
  const colorsOf = (colors?: Uint8Array) =>
    colors && [...colors].map((value) => value.toString(16).padStart(2, '0')).join('').match(/.{6}/g);

  it('is placed and scaled as its author wanted', () => {
    const model = `<model unit="centimeter"><resources>${solid('1')}
      <object id="2"><components><component objectid="1" transform="1 0 0 0 1 0 0 0 1 5 0 0"/></components></object>
      </resources><build><item objectid="2" transform="0 1 0 -1 0 0 0 0 1 0 0 7"/><item objectid="1" printable="0"/></build></model>`;
    const mesh = readThreeMf(pack({ '3D/3dmodel.model': model }));
    // Moved by 5 mm along x, then turned a quarter, then raised by 7 mm.
    expect(rounded(mesh.positions)).toEqual([0, 5, 7, 0, 15, 7, -10, 5, 7]);
    expect(mesh.color).toBeUndefined();
  });

  /** As Bambu Studio and OrcaSlicer save a project: objects in their own files. */
  const project = {
    '3D/3dmodel.model': `<model unit="millimeter" xmlns:p="p"><resources>
      <object id="10"><components><component p:path="/3D/Objects/a.model" objectid="1"/><component p:path="/3D/Objects/a.model" objectid="2"/><component p:path="/3D/Objects/a.model" objectid="3"/></components></object>
      <object id="20"><components><component p:path="/3D/Objects/b.model" objectid="1"/></components></object>
      </resources><build><item objectid="10"/><item objectid="20" transform="1 0 0 0 1 0 0 0 1 300 0 0"/></build></model>`,
    '3D/Objects/a.model': `<model><resources>${solid('1')}${solid('2', 'paint_color="481"')}${solid('3')}</resources><build/></model>`,
    '3D/Objects/b.model': `<model><resources>${solid('1')}</resources></model>`,
    'Metadata/project_settings.config': JSON.stringify({ filament_colour: ['#FF0000FF', '#00FF00', '#0000FF'] }),
    'Metadata/model_settings.config': `<config>
      <object id="10"><metadata key="name" value="lamp"/><metadata key="extruder" value="1"/>
        <part id="1" subtype="normal_part"><metadata key="extruder" value="3"/></part>
        <part id="2" subtype="normal_part"/>
        <part id="3" subtype="negative_part"/></object>
      <object id="20"><metadata key="extruder" value="2"/></object>
      <plate><metadata key="plater_id" value="1"/><model_instance><metadata key="object_id" value="10"/></model_instance></plate>
      <plate><metadata key="plater_id" value="2"/><model_instance><metadata key="object_id" value="20"/></model_instance></plate>
    </config>`,
  };

  it('has the colours of its parts and of what is painted on them', () => {
    const mesh = readThreeMf(pack(project), 1);
    // The first part is blue. The second one is painted, half green and half red. The third is a hole.
    expect(colorsOf(mesh.colors)).toEqual(['0000ff', '00ff00', 'ff0000']);
  });

  it('draws an object that was painted in Cura in its own colour', () => {
    // The picture that goes around it holds numbers and no colour, and it is not looked at.
    const painted = solid('1').replaceAll('<triangle ', '<triangle pid="3" p1="0" p2="1" p3="2" ');
    const about = '<m:texture2d id="2" path="3D/Textures/1.png"/><m:texture2dgroup id="3" texid="2"><m:tex2coord u="0" v="0"/></m:texture2dgroup>';
    const show = (inside: string) =>
      readThreeMf(pack({ '3D/3dmodel.model': `<model><resources>${inside}</resources><build><item objectid="1"/></build></model>` }));
    expect(show(about + painted)).toEqual(show(solid('1')));
  });

  it('leaves out what Cura puts there to change the others', () => {
    const about = (kind: string, value = 'True') =>
      `<metadatagroup><metadata name="cura:drop_to_buildplate">True</metadata><metadata name="cura:${kind}">${value}</metadata></metadatagroup>`;
    const inside = (id: string, more: string) => solid(id).replace(/<object[^>]*>/, (start) => `${start}${more}`);
    const model = [
      inside('1', about('infill_sparse_density', '80')), inside('2', about('anti_overhang_mesh')), inside('3', about('support_mesh')),
      inside('4', about('anti_overhang_mesh', 'False')),
      '<object id="5"><components><component objectid="1"/><component objectid="2"/></components></object>',
    ].join('');
    const show = (...items: number[]) =>
      readThreeMf(pack({ '3D/3dmodel.model': `<model><resources>${model}</resources><build>${items.map((id) => `<item objectid="${id}"/>`).join('')}</build></model>` })).positions.length;
    const one = show(1);
    expect(one).toBeGreaterThan(0);
    expect(show(5)).toBe(one);
    expect(show(3)).toBe(0);
    expect(show(4, 1, 2, 3)).toBe(2 * one);
  });

  it('shows one plate at a time', () => {
    const second = readThreeMf(pack(project), 2);
    expect(rounded(second.positions)).toEqual([300, 0, 0, 301, 0, 0, 300, 1, 0]);
    expect(second.color).toBe('#00ff00');
    expect(readThreeMf(pack(project)).positions).toHaveLength(36);
  });

  it('has the colours of a CAD program', () => {
    const model = `<model><resources>
      <basematerials id="5"><base name="a" displaycolor="#112233"/><base name="b" displaycolor="#445566"/></basematerials>
      <m:colorgroup id="6"><m:color color="#778899"/></m:colorgroup>
      ${solid('1', '', 'pid="5" pindex="1"')}${solid('2', 'pid="6" p1="0"')}</resources>
      <build><item objectid="1"/><item objectid="2"/></build></model>`;
    expect(colorsOf(readThreeMf(pack({ '3D/3dmodel.model': model })).colors)).toEqual(['445566', '778899']);
  });

  it('is read whatever the way it is written', () => {
    const model = `<?xml version="1.0"?>\n<!-- a > b --><m:model unit='inch'><m:object id='1'><m:mesh><m:vertices>
      <m:vertex\n x='1e0' y="+.5" z = "-0.123456789012345678"/><m:vertex z="0" x="1" y="0" extra="9"></m:vertex><m:vertex x="0" y="1" z="0"/>
      </m:vertices><m:triangles><m:triangle v3='2' v2='1' v1='0'/><m:triangle v1="0" v2="1" v3="99"/></m:triangles></m:mesh></m:object>
      <m:build><m:item objectid='1'/><m:item objectid="7"/></m:build></m:model`;
    const mesh = readThreeMf(pack({ '3D/3dmodel.model': model }));
    expect(rounded(mesh.positions)).toEqual([
      25.4, 12.7, -3.14, 25.4, 0, 0, 0, 25.4, 0,
      25.4, 12.7, -3.14, 25.4, 0, 0, 0, 0, 0,
    ]);
  });

  it('only unpacks the objects of the plate', () => {
    const broken = { ...project, '3D/Objects/b.model': '<model><resources/></model>' };
    expect(readThreeMf(pack(broken), 1).positions).toHaveLength(27);
    expect(readThreeMf(pack(broken), 2).positions).toHaveLength(0);
  });

  it('is still shown when its settings cannot be read', () => {
    const files = { ...project, 'Metadata/project_settings.config': 'not json' };
    expect(read(pack(files) as Uint8Array<ArrayBuffer>, '3mf', 1).positions).toHaveLength(27);
  });
});

describe('what two versions share', () => {
  const part = [...box([20, 20, 10]), ...box([5, 5, 5], [2, 2, 10])];
  const moved = (numbers: number[], by: number) => new Float32Array(numbers.map((value, i) => (i % 3 ? value : value + by)));
  /** The same surface, written by another program: other first corners, another order, and rounding. */
  const rewritten = (numbers: number[]) => {
    const triangles = Array.from({ length: numbers.length / 9 }, (_, i) => numbers.slice(i * 9, i * 9 + 9));
    return new Float32Array(triangles.reverse().flatMap((one) => [...one.slice(3), ...one.slice(0, 3)]).map((value) => value + 1e-4));
  };
  const codes = (color: number) => new Uint32Array(part.length / 9).fill(color);

  it('is everything when only the colours changed', () => {
    const now = new Float32Array(part);
    for (const old of [now.slice(), moved(part, 30), rewritten(part)]) {
      const found = compare(now, old, undefined, [codes(5), codes(5)]);
      expect(found).toMatchObject({ same: true, recolored: false, added: 0, removed: 0 });
      expect(found.current.outside.some(Boolean)).toBe(false);
      expect(found.gone).toHaveLength(0);
    }
    expect(compare(now, moved(part, 30), undefined, [codes(5)])).toMatchObject({ same: true, recolored: true });
    const one = codes(5);
    one[3] = 9;
    expect(compare(now, now.slice(), undefined, [one, codes(5)]).recolored).toBe(true);
  });

  it('is not everything when a surface is inside out, nor when something is gone', () => {
    const inside = Array.from({ length: part.length / 9 }, (_, i) => part.slice(i * 9, i * 9 + 9)).flatMap((one) => [...one.slice(3, 6), ...one.slice(0, 3), ...one.slice(6)]);
    expect(compare(new Float32Array(part), new Float32Array(inside)).same).toBe(false);
    const less = compare(new Float32Array(box([20, 20, 10])), new Float32Array(part));
    expect(less.same).toBe(false);
    expect(less.removed).toBeCloseTo(125, -1);
    // The colours of what stayed are told as well.
    expect(less.recolored).toBe(false);
    const [now, old] = [new Float32Array(box([20, 20, 10])), new Float32Array(part)];
    expect(compare(now, old, undefined, [new Uint32Array(12).fill(5), codes(5)]).recolored).toBe(false);
    expect(compare(now, old, undefined, [new Uint32Array(12).fill(9), codes(5)])).toMatchObject({ same: false, recolored: true });
    expect(less.gone.length).toBeGreaterThan(0);
  });

  it('leaves the change as it was found before, whatever is shared', () => {
    // A long plate, most of which is the same: a step appears at one end.
    const plate = Array.from({ length: 12 }, (_, i) => box([10, 10, 5], [i * 10.5, 0, 0])).flat();
    const step = box([10, 10, 3], [0, 0, 5]);
    const found = compare(new Float32Array([...plate, ...step]), new Float32Array(plate));
    expect(found.added).toBeCloseTo(300, -1);
    expect(found.removed).toBeLessThan(5);
    const reds = [...found.current.outside.entries()].filter(([, flag]) => flag).map(([triangle]) => triangle);
    expect(reds.length).toBeGreaterThan(0);
    for (const triangle of reds) {
      const corners = found.current.positions.subarray(triangle * 9, triangle * 9 + 9);
      expect(Math.max(...[0, 3, 6].map((at) => corners[at] as number))).toBeLessThanOrEqual(10.01);
    }
  });
});

describe('comparing', () => {
  const old = new Float32Array(box([20, 20, 10]));
  /** Marked surface at a place. */
  const reds = ({ current }: ReturnType<typeof compare>) => {
    const found: number[][] = [];
    for (const [i, flag] of current.outside.entries()) {
      if (flag) found.push(rounded(current.positions.subarray(i * 9, i * 9 + 9)));
    }
    return found.flat();
  };

  it('finds what was added on top, and nothing else', () => {
    const taller = new Float32Array(box([20, 20, 14]));
    const result = compare(taller, old);
    expect(result.added).toBeCloseTo(1600, -2);
    expect(result.removed).toBeCloseTo(0);
    expect(result.gone).toHaveLength(0);
    const heights = reds(result).filter((_, i) => i % 3 === 2);
    expect(heights.reduce((low, z) => Math.min(low, z))).toBeGreaterThan(9.5);
    expect(result.before.z).toBe(10);
    expect(result.after.volume).toBeCloseTo(5600);
  });

  it('finds what is gone', () => {
    const result = compare(old, new Float32Array(box([20, 20, 14])));
    expect(result.removed).toBeCloseTo(1600, -2);
    expect(reds(result)).toHaveLength(0);
    expect(result.gone.length).toBeGreaterThan(0);
  });

  it.each([
    ['touch', [10, 10, 6], [5, 5, 10], 600],
    // From the same ground, through the first one: only what stands out is new.
    ['overlap', [10, 10, 16], [5, 5, 0], 600],
    ['stand apart', [10, 10, 6], [40, 0, 0], 600],
  ])('counts bodies that %s', (how, size, place, volume) => {
    const more = new Float32Array([...old, ...box(size as [number, number, number], place as [number, number, number])]);
    const result = compare(more, old);
    expect(Math.abs(result.added - volume)).toBeLessThan(volume * 0.05);
    expect(result.removed).toBeLessThan(1);
    expect(result.gone).toHaveLength(0);
    const heights = reds(result).filter((_, i) => i % 3 === 2);
    expect(Math.max(...heights)).toBe((place[2] ?? 0) + (size[2] ?? 0));
    // What is inside of the first body is not a change.
    if (how === 'overlap') expect(Math.min(...heights)).toBeGreaterThan(9.5);
    const back = compare(old, more);
    expect(Math.abs(back.removed - volume)).toBeLessThan(volume * 0.05);
    expect(reds(back)).toHaveLength(0);
  });

  it('bears a surface that is the wrong way round', () => {
    const flip = (positions: Float32Array, only: (triangle: number) => boolean) => {
      const turned = positions.slice();
      for (let i = 0; i < positions.length; i += 9) {
        if (!only(i / 9)) continue;
        turned.set(positions.subarray(i + 3, i + 6), i + 6);
        turned.set(positions.subarray(i + 6, i + 9), i + 3);
      }
      return turned;
    };
    const taller = new Float32Array(box([20, 20, 14]));
    for (const only of [() => true, (triangle: number) => triangle % 3 === 0]) {
      const result = compare(flip(taller, only), old);
      expect(result.added, String(only)).toBeGreaterThan(1500);
      expect(result.added, String(only)).toBeLessThan(1700);
      expect(result.removed).toBeCloseTo(0);
      expect(reds(result).filter((_, i) => i % 3 === 2).every((z) => z > 9.5)).toBe(true);
    }
  });

  it('gives signs of life all along, and never goes back', () => {
    // The page stops a worker that says nothing for ten seconds: each step has to say something.
    // Many small boxes, of which the last one grows.
    const parts = (last: number) => new Float32Array(Array.from({ length: 150 }, (_, i) => box([1, 1, i === 149 ? last : 1], [i * 2, 0, 0])).flat());
    const tell = vi.fn();
    const shares = () => tell.mock.calls.map(([share]) => share as number);
    expect(compare(parts(1), parts(1), tell).same).toBe(true);
    expect(shares().length).toBeGreaterThan(3);
    tell.mockClear();
    expect(compare(parts(2), parts(1), tell).added).toBeGreaterThan(0);
    // Two trees, their edges, and the triangles that both have: all of it before anything is marked.
    expect(shares().findIndex((share) => share > 0)).toBeGreaterThan(50);
    expect(shares()).toEqual(shares().toSorted((a, b) => a - b));
  });

  it('is not fooled by a part that was saved elsewhere', () => {
    const moved = new Float32Array(box([20, 20, 10], [200, -50, 3]));
    const result = compare(old, moved);
    expect([result.added, result.removed]).toEqual([expect.closeTo(0), expect.closeTo(0)]);
    expect(reds(result)).toHaveLength(0);
  });
});

describe('surfaces', () => {
  const directions = (positions: number[]) => {
    const normals = normalsOf(new Float32Array(positions));
    return Array.from({ length: normals.length / 4 }, (_, i) =>
      [...normals.subarray(i * 4, i * 4 + 3)].map((value) => Math.round((value / 32_767) * 100) / 100),
    );
  };

  it('stay sharp on the edges of a box', () => {
    for (const direction of directions(box([10, 20, 30]))) {
      expect(direction.map(Math.abs).sort()).toEqual([0, 0, 1]);
    }
  });

  it('are smooth on a curve', () => {
    // Two strips that make a small angle share the direction of their common side.
    const [a, b, c, d, e] = [[0, 0, 0], [0, 9, 0], [10, 0, 0], [10, 9, 0], [20, 0, 2]];
    const found = directions([a, c, b, b, c, d, c, e, d].flat() as number[]);
    expect(found[0]).toEqual([0, 0, 1]);
    const [x = 0, , z = 0] = found[4] ?? [];
    expect(x).toBeLessThan(0);
    expect(z).toBeGreaterThan(0.9);
    expect(found[6]).toEqual(found[4]);
    // A triangle without surface has no direction, and breaks nothing.
    expect(directions([...(a ?? []), ...(a ?? []), ...(a ?? [])])).toEqual([[0, 0, 0], [0, 0, 0], [0, 0, 0]]);
  });

  it('have the colours of the file, as light', () => {
    const lights = lightsOf(new Uint8Array([255, 0, 0, 0, 0, 0]));
    expect([...lights.subarray(0, 4)]).toEqual([255, 0, 0, 255]);
    expect(lights).toHaveLength(24);
    // Black filament is drawn dark grey.
    expect([...lights.subarray(12, 16)]).toEqual([20, 20, 20, 255]);
    const marked = paint(new Uint8Array([0, 1]), '#000000', '#ff0000');
    expect([...marked.subarray(8, 16)]).toEqual([0, 0, 0, 255, 255, 0, 0, 255]);
  });
});

describe('the worker', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('prepares objects, and reads each file once', async () => {
    const fetch = vi.fn(async (url: string) => {
      if (url === '/lost') return Response.json({ code: 'file_missing', message: '' }, { status: 404 });
      if (url === '/proxy') return new Response('<h1>Not found</h1>', { status: 404 });
      if (url === '/odd') return Response.json(null, { status: 404 });
      return new Response(binaryStl(url === '/empty' ? [] : box([10, 10, url === '/2' ? 8 : 5])));
    });
    vi.stubGlobal('fetch', fetch);
    const [first, second] = ['/1', '/2'].map((url) => ({ url, format: 'stl' as const }));
    if (!first || !second) throw new Error('unreachable');
    const loaded = (await answer({ kind: 'load', source: second })) as Loaded;
    expect(loaded.shape).toMatchObject({ x: 10, y: 10, z: 8 });
    expect(loaded.normals).toHaveLength((loaded.positions.length / 3) * 4);
    expect(boundsOf(loaded.positions).min).toEqual([-5, -5, 0]);

    const compared = (await answer({ kind: 'compare', source: second, previous: first })) as Compared;
    expect(compared.added).toBeCloseTo(300, -2);
    expect(compared.marks).toHaveLength(compared.current.positions.length / 9);
    expect(fetch).toHaveBeenCalledTimes(2);
    await expect(answer({ kind: 'load', source: { url: '/empty', format: 'stl' } })).rejects.toThrow('nothing to show');
    // Whoever answers, and whatever it says.
    for (const [url, code] of [['/lost', 'file_missing'], ['/proxy', ''], ['/odd', '']] as const) {
      const lost = answer({ kind: 'compare', source: second, previous: { url, format: 'stl' } });
      await expect(lost).rejects.toEqual(new Refused(url, 404, code));
      await expect(lost).rejects.toMatchObject({ url, status: 404, code });
    }
  });
});
