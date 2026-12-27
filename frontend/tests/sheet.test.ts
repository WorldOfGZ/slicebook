import { DOMWrapper, flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Print, Project, ProjectFile, Sheet, Spool, Version } from '@/api/client';
import ArticlePicture from '@/components/ArticlePicture.vue';
import UiStepper from '@/components/UiStepper.vue';
import UiTick from '@/components/UiTick.vue';
import { draw, drawLow, drawReal } from '@/drawings';
import { sheetAddressOf } from '@/label';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import { freeBox } from '@/views/project/sheet';
import SheetView from '@/views/project/SheetView.vue';

import { agree, EMPTY, fail, NOBODY, serve, signedIn, TAKEN } from './server';

vi.mock('@/three/read', () => ({ formatOf: () => undefined }));

const PROJECT = '01a2afa6-5365-7179-9450-e1b4cbd17e8b';
const SHEET = `/projects/${PROJECT}/sheet`;
const page = new DOMWrapper(document.body);

const filament = (type: string, color: string, grams: number) => ({ type, color, grams, metres: 1 });
const plate = (number: number, seconds: number, grams: number, more = {}) => ({
  number, name: '', seconds, grams, layers: 100, objects: [], picture: true, pieces: [], filaments: [filament('PETG', '#f0b010', grams)], ...more,
});
const version = (number: number, plates: object[] = [], more: Partial<Version> = {}): Version => ({
  number, size: 1000, sha256: 'hash', sent_as: null, comment: '', created_at: '2026-12-21T18:00:00Z', author: 'owner', analysis: 'done',
  details: plates.length ? ({ slicer: 'OrcaSlicer 2.5', printer: null, nozzle: 0.4, layer_height: 0.2, plates, bed: [], personal: [], variants: [], photos: 0, slicing: null } as unknown as Version['details']) : null,
  shape: null, picture: null, light: [], cost: null, side: 0, sources: [], ...more,
});
const file = (id: string, role: ProjectFile['role'], versions: Version[], more: Partial<ProjectFile> = {}): ProjectFile => ({
  id, name: id, role, color: null, cleaned: true, good: null, quantity: 1, yields: 1, versions, ...more,
});
const PICTURE = { width: 0.8, tag: 'tag', color: null, side: 0 } as unknown as Version['picture'];
const FILES = [
  file('arm.gcode', 'sliced', [version(3, [plate(1, 8280, 38)])], { quantity: 2 }),
  file('ball.gcode', 'sliced', [version(1, [plate(1, 4320, 24, { picture: false })], { sources: [{ file_id: 'ball.stl', number: 1 }] })], { yields: 2 }),
  file('ball.stl', 'mesh', [version(1, [], { picture: PICTURE })]),
  file('knob.stl', 'mesh', [version(2)]),
];
const HARDWARE: Project['hardware'] = [
  { id: 'h1', article_id: 'screw', name: 'M3 x 12 screw', quantity: 4, price: 0.06, reference: 'DIN 912', link: 'https://www.screws.example/m3' },
  { id: 'h2', article_id: 'head', name: 'Ball head', quantity: 1, price: null, reference: '', link: '' },
  { id: 'h3', article_id: 'rod', name: 'M8 x 120 rod', quantity: 1, price: 2.5, reference: '', link: 'https://rods.example/m8' },
];
const project = (more: Partial<Project> = {}): Project => ({
  id: PROJECT, title: 'Camera mount', description: '', status: 'active', role: 'owner', tags: [], cover: 'ball.stl', folder: 'camera-mount', ...NOBODY, size: TAKEN,
  created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z', files: FILES, notes: [], photos: [], links: [], prints: [], hardware: HARDWARE,
  complete: { ...EMPTY, currency: 'EUR' }, made: null, planned: [], members: [], ...more,
});
const line = (file_id: string, number: number, needed: number, more: Partial<Sheet['prints'][number]> = {}) => ({ file_id, number, plate: null, needed, ticked: [], noted: 0, ...more });
const sheet = (more: Partial<Sheet> = {}): Sheet => ({
  objects: 1,
  prints: [line('arm.gcode', 3, 2), line('ball.gcode', 1, 1), line('knob.stl', 2, 1)],
  articles: [
    { hardware_id: 'h1', shape: 'screw', needed: 4, have: 0 }, { hardware_id: 'h2', shape: 'box', needed: 1, have: 0 }, { hardware_id: 'h3', shape: 'rod', needed: 1, have: 0 },
  ],
  filaments: [], ...more,
});
const spool = (id: string, more: Partial<Spool> = {}): Spool => ({
  id, number: id, name: 'Halden Yellow', brand: 'Halden', material: 'PETG', color: '#f0b010', look: null, left: 640, full: 1000, price_per_kg: null,
  location: 'Shelf 1', used_at: null, page: null, source: 'Spoolman', zero_price: false, ...more,
} as Spool);

interface Visit {
  of?: Partial<Project>;
  its?: Partial<Sheet>;
  routes?: Parameters<typeof serve>[0];
  /** What the manager of the spools answers, when there is one. */
  spools?: unknown;
  wide?: boolean;
  address?: string;
}
/** The page of the sheet, as someone who is signed in opens it. */
async function visit({ of = {}, its = {}, routes = {}, spools, wide = true, address }: Visit = {}) {
  vi.spyOn(window, 'matchMedia').mockReturnValue({ matches: wide, addEventListener() {}, removeEventListener() {} } as unknown as MediaQueryList);
  const requests = serve({ [`GET /projects/${PROJECT}`]: project(of), [`GET ${SHEET}`]: sheet(its), ...(spools ? { 'GET /spools': spools } : {}), ...routes });
  const pinia = createPinia();
  setActivePinia(pinia);
  useSession().apply({ ...signedIn(), features: spools ? ['filament_source'] : [], public_address: address ?? null });
  await router.push(SHEET);
  const wrapper = mount(SheetView, { global: { plugins: [pinia, router] }, attachTo: document.body });
  await flushPromises();
  return { wrapper, requests };
}
const texts = (wrapper: VueWrapper, selector: string) => wrapper.findAll(selector).map((one) => one.text());
const box = (label: string) => {
  const found = page.findAll('[role="checkbox"]').find((one) => one.attributes('aria-label')?.replaceAll('\u00a0', ' ') === label);
  if (!found) throw new Error(`no box "${label}"`);
  return found;
};
const isTicked = (label: string) => box(label).attributes('aria-checked') === 'true';
const click = async (label: string) => {
  const found = page.findAll('button').find((one) => (one.attributes('aria-label') ?? one.text()) === label);
  if (!found) throw new Error(`no button "${label}"`);
  await found.trigger('click');
  await flushPromises();
};
const touch = async (label: string) => {
  await box(label).trigger('click');
  await flushPromises();
};
/** What was asked for, without what was only read. */
const changes = (requests: { route: string; body: unknown }[]) => requests.filter(({ route }) => !route.startsWith('GET')).map(({ route, body }) => [route.replace(SHEET, ''), body]);
const print = (more: Partial<Print> = {}): Print => ({
  id: 'a', printed_at: '2026-11-03T20:15:00Z', result: 'success', cause: null, version: { file_id: 'arm.gcode', number: 3 }, file_name: 'arm.gcode', number: 3,
  plate: null, printer: 'Workshop printer', seconds: 9000, grams: 40, notes: '', author: 'owner', photos: [], cost: null, failed_pieces: [], lost: null, lost_cost: null,
  spools: [{ id: '1', source: 'Spoolman', name: 'Halden Yellow', material: 'PETG', color: '#f0b010', look: null, grams: 40 }], ...more,
});

describe('a drawing outside of its drawer', () => {
  it('is as wide as there, without the room over it', () => {
    const { drawing, view } = drawLow('screw', 'M3 x 12');
    expect(drawing).toEqual(draw('screw', 'M3 x 12'));
    const [, top = 0, wide, high = 0] = view.split(' ').map(Number);
    expect(wide).toBe(32);
    expect(top).toBeGreaterThan(5);
    expect(top + high).toBeLessThanOrEqual(16);
  });

  it.each([
    // The head of a screw is as high as its thread is wide.
    ['screw', 'M5 x 25', 30], ['screw', 'M8 x 80', 88], ['insert', '4 x 5,7', 4], ['disc', 'Magnet 40 x 5 mm', 40], ['spring', '6 x 60', 60],
  ] as const)('is at its real size on paper: %s %s', (shape, name, millimetres) => {
    const { wide, high, real } = drawReal(shape, name);
    expect(real).toBe(true);
    expect(Math.abs(wide - millimetres)).toBeLessThan(2);
    expect(high).toBeGreaterThan(1);
    expect(high).toBeLessThan(60);
  });

  it.each([['screw', 'Wood screw'], ['screw', 'M8 x 900'], ['bearing', 'Bearing 608'], ['box', 'Ball head'], ['cable', '2 x 0.5']] as const)('says when it cannot be: %s %s', (shape, name) => {
    const { drawing, real, wide } = drawReal(shape, name);
    expect(real).toBe(false);
    expect(wide).toBeLessThan(33);
    expect(drawing).toEqual(draw(shape, name));
  });

  it('is in millimetres once it is on paper', () => {
    const svg = mount(ArticlePicture, { props: { shape: 'screw', name: 'M5 x 25', fit: 'paper' } }).get('svg');
    expect(svg.attributes('style')).toMatch(/width: 30\.6mm/);
    expect(mount(ArticlePicture, { props: { shape: 'box', fit: 'paper' } }).get('svg').attributes('style')).toMatch(/mm/);
    expect(mount(ArticlePicture, { props: { shape: 'box' } }).get('svg').attributes('style')).toBeUndefined();
  });
});

describe('the address of a sheet', () => {
  it('is short, and leads to it once signed in', async () => {
    setActivePinia(createPinia());
    useSession().apply(signedIn());
    const { pathname } = new URL(sheetAddressOf('https://prints.example.com', PROJECT));
    expect(pathname).toMatch(/^\/b\/[\w-]{22}$/);
    await router.push(pathname);
    expect(router.currentRoute.value.path).toBe(SHEET);
    await router.push('/b/damaged');
    expect(router.currentRoute.value.path).toBe('/unknown');
  });
});

describe('a box and a number', () => {
  it('says which one it is until it is ticked', async () => {
    const wrapper = mount(UiTick, { props: { modelValue: false, label: 'Print 2', number: 2 } });
    expect(wrapper.text()).toBe('2');
    await wrapper.get('button').trigger('click');
    expect(wrapper.emitted('update:modelValue')).toEqual([[true]]);
    await wrapper.setProps({ modelValue: true });
    expect([wrapper.text(), wrapper.find('svg').exists()]).toEqual(['', true]);
  });

  it('stops at both ends', async () => {
    const wrapper = mount(UiStepper, { props: { modelValue: 1, label: 'Objects', less: 'Less', more: 'More', text: '1 object', min: 1, max: 2 } });
    const [less, more] = wrapper.findAll('button');
    await less?.trigger('click');
    expect(wrapper.emitted()).not.toHaveProperty('update:modelValue');
    expect(less?.attributes('aria-disabled')).toBe('true');
    await more?.trigger('click');
    await wrapper.setProps({ modelValue: 2 });
    await more?.trigger('click');
    expect(wrapper.emitted('update:modelValue')).toEqual([[2]]);
  });

  it('knows the first box that is free', () => {
    expect(freeBox(line('a', 1, 3, { ticked: [1, 3] }))).toBe(2);
    expect(freeBox(line('a', 1, 1, { ticked: [1] }))).toBeUndefined();
  });
});

describe('the sheet of a project', () => {
  beforeEach(() => vi.useRealTimers());

  it('says what is left to print, and what each print takes', async () => {
    const { wrapper } = await visit({ its: { prints: [line('arm.gcode', 3, 2, { ticked: [1], noted: 1 }), line('ball.gcode', 1, 1), line('knob.stl', 2, 1), line('gone.gcode', 1, 1)] } });
    expect(texts(wrapper, '.print .text')).toEqual([
      'arm.gcode, v32 h 18 min, 38 g eachPETG, yellowOne is in the journal',
      'ball.gcode, v11 h 12 min, 24 gPETG, yellowOne print makes 2.',
      'knob.stl, v2Not sliced yet',
    ]);
    expect(texts(wrapper, '.head strong')).toEqual(['3 prints, 3 h 30 min, 62 g left', '€2.74, 1 without a price']);
    expect(texts(wrapper, '.head .muted')).toEqual(['1 of 4', '0 of 3']);
    expect(wrapper.get('[role="progressbar"]').attributes('aria-valuenow')).toBe('14');
    // Its own plate, or else what it was made from. What nobody opened has none.
    const pictures = wrapper.findAll('.print .picture').map((one) => one.find('img').exists() && one.get('img').attributes('src'));
    expect(pictures).toEqual([expect.stringContaining('arm.gcode/versions/3/picture?plate=1'), expect.stringContaining('ball.stl/versions/1/picture?tag=tag'), false]);
  });

  it('tells the plates apart, and what the last good print took', async () => {
    const two = file('case.gcode', 'sliced', [version(1, [plate(1, 60, 5, { name: 'Lid' }), plate(2, 120, 9, { filaments: [filament('PLA', '#1d1f21', 6), filament('PETG', '#ffffff', 3)] })])]);
    const { wrapper } = await visit({
      of: { files: [two, ...FILES], prints: [print()] },
      its: { prints: [line('case.gcode', 1, 1, { plate: 1 }), line('case.gcode', 1, 1, { plate: 2 }), line('arm.gcode', 3, 1)] },
    });
    expect(texts(wrapper, '.print .text')).toEqual([
      'case.gcode, v1, Plate 1, Lid1 min, 5 gPETG, yellow',
      'case.gcode, v1, Plate 22 min, 9 gPLA, black, 6 gPETG, white, 3 g',
      'arm.gcode, v32 h 30 min, 40 gHalden Yellow',
    ]);
  });

  it('ticks a print at once, then keeps what the server says', async () => {
    let answer: (value: Sheet) => void = () => undefined;
    const { wrapper, requests } = await visit({ routes: { [`PUT ${SHEET}/prints`]: () => new Promise((resolve) => (answer = resolve)) } });
    expect(isTicked('Print 2 of arm.gcode, v3')).toBe(false);
    await touch('Print 2 of arm.gcode, v3');
    expect(isTicked('Print 2 of arm.gcode, v3')).toBe(true);
    expect(changes(requests)).toEqual([['PUT /prints', { file_id: 'arm.gcode', plate: null, box: 2, ticked: true }]]);
    // The next one waits for its turn, and what the first answer says is old by then.
    await touch('Print 1 of ball.gcode, v1');
    expect(changes(requests)).toHaveLength(1);
    answer(sheet());
    await flushPromises();
    expect(isTicked('Print 2 of arm.gcode, v3')).toBe(true);
    expect(changes(requests)[1]).toEqual(['PUT /prints', { file_id: 'ball.gcode', plate: null, box: 1, ticked: true }]);
    answer(sheet({ prints: [line('arm.gcode', 3, 2, { ticked: [2] }), line('ball.gcode', 1, 1, { ticked: [1] }), line('knob.stl', 2, 1, { ticked: [1], noted: 1 })] }));
    await flushPromises();
    expect(isTicked('Print 1 of knob.stl, v2')).toBe(true);
    await touch('Print 2 of arm.gcode, v3');
    expect(isTicked('Print 2 of arm.gcode, v3')).toBe(false);
    expect(changes(requests)[2]).toEqual(['PUT /prints', { file_id: 'arm.gcode', plate: null, box: 2, ticked: false }]);
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  });

  it('goes back to how things are when a tick did not go through', async () => {
    const { wrapper, requests } = await visit({ routes: { [`PUT ${SHEET}/articles/h1`]: fail(500, 'internal'), [`PUT ${SHEET}/articles/h3`]: sheet() } });
    await touch('4 x M3 x 12 screw');
    expect(wrapper.get('[role="alert"]').text()).toBeTruthy();
    expect(isTicked('4 x M3 x 12 screw')).toBe(false);
    expect(requests.at(-1)?.route).toMatch(/^GET/);
    // It is said until the next change.
    await touch('1 x M8 x 120 rod');
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  });

  it('says what is to buy, what one has of it, and what that leaves to pay', async () => {
    const some = sheet({ objects: 2 }).articles.map((one) => (one.hardware_id === 'h1' ? { ...one, needed: 8, have: 5 } : one.hardware_id === 'h3' ? { ...one, have: 1 } : one));
    const { wrapper, requests } = await visit({ its: { articles: some }, routes: { [`PUT ${SHEET}/articles/h1`]: sheet(), [`PUT ${SHEET}/articles/h3`]: sheet() } });
    expect(texts(wrapper, '.buy li')).toEqual([
      '8 x M3 x 12 screwDIN 912, screws.exampleYou have 5, 3 missing€0.18', '1 x Ball head', '1 x M8 x 120 rod rods.example€2.50',
    ].map((text) => expect.stringMatching(new RegExp(text.replaceAll(' ', '\\s*').replace(/[.€]/g, '\\$&')))));
    expect(texts(wrapper, '.buy .head strong')).toEqual(['€0.18, 1 without a price left']);
    expect(wrapper.get('.buy a').attributes()).toMatchObject({ href: 'https://www.screws.example/m3', rel: 'noopener noreferrer' });
    await touch('8 x M3 x 12 screw');
    expect(changes(requests)).toEqual([['PUT /articles/h1', { have: 8 }]]);
    await touch('1 x M8 x 120 rod');
    expect(changes(requests)[1]).toEqual(['PUT /articles/h3', { have: 1 }]);
  });

  it('says nothing of a price while nobody said in which currency', async () => {
    const { wrapper } = await visit({ of: { complete: EMPTY } });
    expect(wrapper.get('.buy').text()).not.toMatch(/€|price/);
  });

  it('has the filament that the spools lack for what is still to be printed', async () => {
    const spools = [spool('1', { left: 60 })];
    const { wrapper, requests } = await visit({ spools, routes: { [`PUT ${SHEET}/filaments`]: (body: unknown) => sheet({ filaments: [body as Sheet['filaments'][number]] }) } });
    // Twice 38 g, and 24 g.
    expect(texts(wrapper, '.buy li').at(-1)).toBe('Halden Yellow100 g needed, the spool has 60 g');
    await touch('40 g Halden Yellow');
    expect(changes(requests)).toEqual([['PUT /filaments', { filament: '1', grams: 40 }]]);
    expect(isTicked('40 g Halden Yellow')).toBe(true);
    expect(wrapper.get('.buy').text()).not.toContain('100 g needed');
    await touch('40 g Halden Yellow');
    expect(changes(requests)[1]).toEqual(['PUT /filaments', { filament: '1', grams: 0 }]);
  });

  it.each([
    ['has enough', [spool('1')], undefined],
    ['has another one', [spool('1', { left: 60 }), spool('2', { left: 900 })], undefined],
    ['has none like it', [spool('1', { material: 'PLA' })], 'PETG, yellow100 g needed, and no spool of it'],
  ])('asks for no filament when the shelf %s', async (_, spools, asked) => {
    const { wrapper } = await visit({ spools });
    expect(texts(wrapper, '.buy li')[3]).toBe(asked);
  });

  it('asks for no filament once everything is printed', async () => {
    const { wrapper } = await visit({ spools: [spool('1', { left: 5 })], its: { prints: [line('arm.gcode', 3, 1, { ticked: [1] })] } });
    expect(wrapper.findAll('.buy li')).toHaveLength(3);
  });

  it('does without the spools when their manager is away', async () => {
    const { wrapper } = await visit({ spools: fail(502, 'integration_failed') });
    expect(wrapper.findAll('.buy li')).toHaveLength(3);
    expect(wrapper.get('.buy [role="status"]:last-child').text()).toBeTruthy();
  });

  it('is for as many objects as one says, once one is done saying it', async () => {
    vi.useFakeTimers();
    const { wrapper, requests } = await visit({ routes: { [`PUT ${SHEET}`]: ({ objects }: { objects: number }) => sheet({ objects }) } as never });
    expect(wrapper.get('.stepper').text()).toBe('1 object');
    await click('One object more');
    await click('One object more');
    expect(wrapper.get('.stepper').text()).toBe('3 objects');
    expect(changes(requests)).toEqual([]);
    vi.advanceTimersByTime(300);
    await flushPromises();
    expect(changes(requests)).toEqual([['PUT ', { objects: 3 }]]);
    expect(wrapper.get('.stepper').text()).toBe('3 objects');
    // Someone who leaves at once said it all the same.
    await click('One object less');
    wrapper.unmount();
    await flushPromises();
    expect(changes(requests)[1]).toEqual(['PUT ', { objects: 2 }]);
  });

  it('counts the prints when there are too many for boxes', async () => {
    const { wrapper, requests } = await visit({
      its: { prints: [line('arm.gcode', 3, 40, { ticked: [1, 3] })] }, routes: { [`PUT ${SHEET}/prints`]: sheet({ prints: [line('arm.gcode', 3, 40, { ticked: [1, 2, 3] })] }) },
    });
    expect(wrapper.findAll('.print [role="checkbox"]')).toHaveLength(0);
    expect(wrapper.get('.many').text()).toBe('2 of 40');
    await click('One print more');
    await click('One print less');
    expect(changes(requests).map(([, body]) => body)).toEqual([{ file_id: 'arm.gcode', plate: null, box: 2, ticked: true }, { file_id: 'arm.gcode', plate: null, box: 3, ticked: false }]);
  });

  it('asks before it unticks everything', async () => {
    let its = sheet({ prints: [line('arm.gcode', 3, 1, { ticked: [1] })] });
    const { wrapper, requests } = await visit({ routes: { [`GET ${SHEET}`]: () => its, [`DELETE ${SHEET}/ticks`]: () => void (its = sheet()) } });
    await agree(requests, () => click('Untick everything'), 'do not count for this sheet any more', 'Untick everything');
    expect(changes(requests)).toEqual([['DELETE /ticks', undefined]]);
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(wrapper.findAll('button').map((one) => one.text())).not.toContain('Untick everything');
  });

  it('stays as it is when that did not go through', async () => {
    await visit({ its: { prints: [line('arm.gcode', 3, 1, { ticked: [1] })] }, routes: { [`DELETE ${SHEET}/ticks`]: fail(500, 'internal') } });
    await click('Untick everything');
    await page.get('[role="dialog"]').findAll('button').at(-1)?.trigger('click');
    await flushPromises();
    expect(page.get('[role="dialog"] [role="alert"]').text()).toBeTruthy();
    expect(isTicked('Print 1 of arm.gcode, v3')).toBe(true);
  });

  it('says so when everything is there', async () => {
    const articles = sheet().articles.map((one) => ({ ...one, have: one.needed }));
    const { wrapper } = await visit({ its: { prints: [line('arm.gcode', 3, 1, { ticked: [1] })], articles } });
    expect(texts(wrapper, '.head strong')).toEqual(['Everything is printed', 'You have everything']);
    expect(wrapper.get('.notice').text()).toContain('untick everything');
  });

  it('is only read by who may not change the project', async () => {
    const { wrapper } = await visit({ of: { role: 'viewer' }, its: { objects: 2, prints: [line('arm.gcode', 3, 2, { ticked: [1] }), line('ball.gcode', 1, 30, { ticked: [1] })] } });
    expect(wrapper.findAll('[role="checkbox"]').every((one) => one.attributes('disabled') !== undefined)).toBe(true);
    expect(wrapper.find('.stepper').exists()).toBe(false);
    expect(wrapper.get('.objects').text()).toBe('2 objects');
    expect(wrapper.text()).toContain('1 of 30');
    expect(texts(wrapper, 'button')).toContain('Print the sheet');
    expect(texts(wrapper, 'button')).not.toContain('Untick everything');
  });

  it('says where things come from while there is nothing', async () => {
    const { wrapper } = await visit({ its: { prints: [], articles: [] } });
    expect(wrapper.get('.empty').text()).toContain('Nothing on this sheet yet');
    expect(wrapper.findAll('button')).toHaveLength(0);
  });

  it('says that one of both is empty', async () => {
    const { wrapper } = await visit({ its: { prints: [] } });
    expect(wrapper.text()).toContain('Nothing to print.');
    wrapper.unmount();
    expect((await visit({ its: { articles: [] } })).wrapper.get('.buy').text()).toContain('Nothing to buy.');
  });

  it('says that the project is not there, and offers to try again', async () => {
    const { wrapper } = await visit({ routes: { [`GET ${SHEET}`]: fail(404, 'not_found') } });
    expect(wrapper.get('.empty').text()).toContain('This project cannot be shown');
    expect(wrapper.findAll('button')).toHaveLength(0);
    wrapper.unmount();
    let down = true;
    const { wrapper: again } = await visit({ routes: { [`GET ${SHEET}`]: () => (down ? Promise.reject(new TypeError('no network')) : sheet()) } });
    down = false;
    await click('Try again');
    expect(again.find('.print').exists()).toBe(true);
  });

  it('is up to date when one comes back to it, and with another project', async () => {
    const OTHER = PROJECT.replace('01a2', '02b3');
    const { wrapper, requests } = await visit({ routes: { [`GET /projects/${OTHER}`]: project({ id: OTHER, title: 'Lamp' }), [`GET /projects/${OTHER}/sheet`]: sheet() } });
    const before = requests.length;
    document.dispatchEvent(new Event('visibilitychange'));
    await flushPromises();
    expect(requests.slice(before).map(({ route }) => route)).toEqual([`GET /projects/${PROJECT}`, `GET ${SHEET}`]);
    await router.push(`/projects/${OTHER}/sheet`);
    await flushPromises();
    expect(wrapper.get('.back').text()).toBe('Lamp');
    expect(wrapper.get('.back').attributes('href')).toBe(`/projects/${OTHER}`);
  });

  it('shows one list at a time on a phone', async () => {
    const { wrapper } = await visit({ wide: false, its: { prints: [line('arm.gcode', 3, 2, { ticked: [1] })] } });
    expect(wrapper.find('.print').exists()).toBe(true);
    expect(wrapper.find('.buy').exists()).toBe(false);
    expect(wrapper.get('.objects .muted').text()).toBe('1 of 5');
    await wrapper.get('[type="radio"][value="buy"]').setValue();
    expect(wrapper.find('.print').exists()).toBe(false);
    // The price is among the words: there is no room for a column.
    expect(wrapper.get('.buy li').text()).toContain('€0.24, DIN 912,');
    await wrapper.get('[aria-label="Actions on the sheet"]').trigger('click');
    await vi.waitFor(() => expect(page.findAll('[role="menuitem"]').map((one) => one.text())).toEqual(['Print the sheet', 'Untick everything']));
    await page.findAll('[role="menuitem"]').at(-1)?.trigger('click');
    await flushPromises();
    expect(page.get('[role="dialog"]').text()).toContain('Untick everything?');
  });
});

describe('the sheet on paper', () => {
  /** What the browser was asked to print. */
  let printed: DOMWrapper<Element>[] = [];
  let sizes: string[] = [];
  beforeEach(() => {
    printed = [];
    sizes = [];
    vi.stubGlobal('CSSStyleSheet', class {
      replaceSync(text: string) { sizes.push(text); }
    });
    Object.defineProperty(document, 'adoptedStyleSheets', { value: [], writable: true, configurable: true });
    // Pictures that come, and one that does not.
    let left = 2;
    HTMLImageElement.prototype.decode = () => (left-- ? Promise.resolve() : Promise.reject(new Error('gone')));
    vi.stubGlobal('print', () => printed.push(new DOMWrapper(document.querySelector('.printed')?.cloneNode(true) as Element)));
  });
  afterEach(() => vi.unstubAllGlobals());
  const paper = async (of: Visit = {}) => {
    const { wrapper } = await visit({ address: 'https://prints.example.com', ...of });
    await click('Print the sheet');
    await vi.waitFor(() => expect(printed).toHaveLength(1));
    return { wrapper, sheet: printed[0] as DOMWrapper<Element> };
  };

  it('has all that the page says, with what is ticked', async () => {
    const { sheet: own } = await paper({ its: { objects: 2, prints: [line('arm.gcode', 3, 4, { ticked: [2] }), line('ball.gcode', 1, 1), line('knob.stl', 2, 30, { ticked: [1] }), line('ball.stl', 1, 30, { ticked: Array.from({ length: 30 }, (_, at) => at + 1) })] } });
    expect(sizes).toEqual(['@page { size: auto; margin: 0 }']);
    expect(own.get('.title').text()).toMatch(/^Camera mountBuild sheet, for 2 objectsPrinted on /);
    expect(own.get('.whole img').attributes()).toMatchObject({ src: expect.stringContaining('ball.stl/versions/1/picture'), loading: 'eager' });
    expect(own.get('.code').text()).toBe('Opens this sheet in Slicebook');
    expect(own.findAll('.head').map((one) => one.text())).toEqual(['To print33 prints, 8 h 06 min, 138 g left', 'To buy€2.74, 1 without a price']);
    expect(own.findAll('.print .boxes').map((one) => one.text().replace(/\s+/g, ' '))).toEqual(['134', '1', '1 of 30', '30 of 30']);
    expect(own.findAll('.print .ticked')).toHaveLength(2);
    // Three on each line, which goes to the next page whole.
    expect(own.findAll('.prints').map((one) => one.findAll('.print').length)).toEqual([3, 1]);
    expect(own.findAll('.buy').map((one) => one.text())).toEqual(['4 xM3 x 12 screwDIN 912screws.example', '1 xBall headDrawing not to scale', '1 xM8 x 120 rodrods.example']);
    expect(own.text()).toContain('if this ruler is 5 cm long');
    expect(own.findAll('.notes .line')).toHaveLength(5);
  });

  it('gives a long drawing the place that it takes', async () => {
    const hardware = ['M3 x 12 screw', 'M8 x 120 rod', 'Magnet 6 x 3 mm', 'M5 x 150 screw'].map((name, at) => ({ ...(HARDWARE[0] as Project['hardware'][number]), id: `h${at}`, name }));
    const shapes = ['screw', 'rod', 'disc', 'screw'] as const;
    const { sheet: own } = await paper({ of: { hardware }, its: { articles: shapes.map((shape, at) => ({ hardware_id: `h${at}`, shape, needed: 1, have: at ? 0 : 1 })) } });
    const shelves = own.findAll('.buys').map((shelf) => shelf.findAll<HTMLElement>('.buy').map(({ element }) => element.style.gridColumnEnd));
    expect(shelves).toEqual([['span 1', 'span 4'], ['span 1'], ['span 5']]);
    expect(own.findAll('.buy .ticked')).toHaveLength(1);
  });

  it('is gone once it is printed', async () => {
    await paper();
    expect(page.find('.printed').exists()).toBe(true);
    window.dispatchEvent(new Event('afterprint'));
    await flushPromises();
    expect(page.find('.printed').exists()).toBe(false);
    expect(document.adoptedStyleSheets).toEqual([]);
  });

  it('has no code when its address only works on this computer, nor a ruler without anything to measure', async () => {
    const { wrapper, sheet: own } = await paper({ address: undefined, of: { files: [], cover: null }, its: { prints: [], articles: [{ hardware_id: 'h2', shape: 'box', needed: 1, have: 0 }] } });
    expect(own.find('.code').exists()).toBe(false);
    expect(own.find('.whole').exists()).toBe(false);
    expect(own.find('.ruler').exists()).toBe(false);
    expect(wrapper.get('.paper').text()).toContain('There is no QR code on it');
  });

  it('has the filament to buy, and says how much', async () => {
    const { sheet: own } = await paper({ spools: [spool('1', { left: 60 })] });
    expect(own.findAll('.buy').at(-1)?.text()).toBe('40 gHalden Yellow100 g needed, the spool has 60 g');
  });

  it('leaves the lines to write on out when the page is full', async () => {
    vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(950);
    const { sheet: own } = await paper();
    expect(own.find('.notes').exists()).toBe(false);
  });

  it('follows the last number of objects, even when it was just said', async () => {
    await visit({ routes: { [`PUT ${SHEET}`]: sheet({ objects: 2 }) } });
    await click('One object more');
    await click('Print the sheet');
    await vi.waitFor(() => expect(printed[0]?.get('.title').text()).toContain('for 2 objects'));
  });
});
