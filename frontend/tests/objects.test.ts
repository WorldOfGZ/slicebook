import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Project, ProjectFile, Version } from '@/api/client';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import { compare, load, prepare } from '@/three/reader';
import { Refused } from '@/three/refused';
import { Stage } from '@/three/stage';
import LibraryView from '@/views/LibraryView.vue';
import ProjectView from '@/views/project/ProjectView.vue';

import { EMPTY, fail, NOBODY, open, serve, signedIn, TAKEN } from './server';

// What draws needs a graphics card: the end-to-end tests cover it.
vi.mock('@/three/reader', () => ({ load: vi.fn(), compare: vi.fn(), prepare: vi.fn() }));
vi.mock('@/three/stage', () => ({ Stage: vi.fn() }));

const page = new DOMWrapper(document.body);
const SHAPE = { x: 72, y: 44, z: 64, volume: 39_900 };
const PATIENCE = { timeout: 4000 };

const version = (number: number, more: Partial<Version> = {}): Version => ({
  number,
  size: 1_200_000,
  sha256: `hash-${number}`,
  sent_as: null,
  comment: '',
  created_at: `2026-12-2${number}T18:00:00Z`,
  author: 'owner',
  analysis: 'none',
  details: null,
  shape: SHAPE,
  picture: { width: 800, height: 600, scale: 0.2, color: '#e8e6e0', side: 0, tag: `t${number}` },
  light: [], cost: null, side: 0,
  sources: [],
  ...more,
});
const ARM: ProjectFile = {
  id: 'arm', name: 'arm.stl', role: 'mesh', color: null, cleaned: true, good: null, quantity: 1, yields: 1, versions: [version(1), version(2)],
};
const plate = (number: number, more = {}) => ({
  number, name: '', seconds: 9360, grams: 41.2, layers: 320, objects: ['Arm.stl'], picture: true, pieces: [],
  filaments: [{ type: 'PETG', color: '#f0b010', grams: 41.2, metres: 13.8 }], ...more,
});
const sliced = (number: number, more: Partial<Version> = {}) =>
  version(number, {
    shape: null, picture: null, analysis: 'done',
    details: {
      slicer: 'OrcaSlicer 2.5', printer: 'Snapmaker U1', nozzle: 0.4, layer_height: 0.2,
      plates: [plate(1)], bed: [], personal: ['account', 'paths'], variants: [], photos: 0,
    },
    ...more,
  });
const PLATE: ProjectFile = {
  id: 'plate', name: 'plate.gcode.3mf', role: 'sliced', color: null, cleaned: true, good: null, quantity: 1, yields: 1, versions: [sliced(3)],
};

const project = (...files: ProjectFile[]): Project => ({
  id: 'p1', title: 'Camera mount', description: '', status: 'active', role: 'owner', tags: [],
  cover: null, folder: 'camera-mount', ...NOBODY, size: TAKEN, created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z',
  files, notes: [], photos: [], links: [], hardware: [], complete: EMPTY, made: null, planned: [], prints: [],
  members: [{ user_id: 'owner-id', username: 'owner', role: 'owner' }],
});

const stage = {
  set: vi.fn(), setLook: vi.fn(), resize: vi.fn(), dispose: vi.fn(), turn: vi.fn(), setFree: vi.fn(), reset: vi.fn(),
  // The pretend browser cannot send its own files.
  snapshot: vi.fn(async () => ({ image: 'drawn' as unknown as Blob, scale: 0.25 })),
};
const surface = { positions: new Float32Array(9), normals: new Int16Array(12) };

beforeEach(() => {
  setActivePinia(createPinia());
  useSession().apply(signedIn());
  vi.mocked(Stage).mockImplementation(function () {
    return stage as unknown as Stage;
  });
  vi.mocked(load).mockResolvedValue({ ...surface, shape: SHAPE });
  vi.mocked(compare).mockResolvedValue({
    marks: new Uint8Array(3), current: surface, gone: surface, added: 7700, removed: 3100,
    before: { ...SHAPE, volume: 35_300 }, after: SHAPE, same: false, recolored: false,
  });
});
afterEach(() => vi.clearAllMocks());

async function show(files: ProjectFile[], routes = {}) {
  const requests = serve({ 'GET /projects/p1': project(...files), ...routes });
  await router.push('/projects/p1');
  const wrapper = await open(ProjectView);
  await vi.waitFor(() => expect(wrapper.find('[aria-busy="true"]').exists()).toBe(false), PATIENCE);
  await flushPromises();
  return { wrapper, requests };
}

async function click(text: string): Promise<void> {
  const button = page.findAll('button').find((one) => one.text() === text);
  if (!button) throw new Error(`no button "${text}"`);
  await button.trigger('click');
  await flushPromises();
}

describe('an object', () => {
  it('is shown, turned with the keyboard, and compared', async () => {
    const { wrapper } = await show([ARM]);
    await vi.waitFor(() => expect(wrapper.find('canvas').exists()).toBe(true), PATIENCE);
    await vi.waitFor(() => expect(stage.set).toHaveBeenCalled(), PATIENCE);
    expect(vi.mocked(load).mock.calls[0]?.[0].url).toMatch(/arm\/versions\/2\/content$/);
    expect(wrapper.text()).toContain('72 x 44 x 64 mm');
    await wrapper.get('canvas').trigger('keydown', { key: 'ArrowLeft' });
    await wrapper.get('canvas').trigger('keydown', { key: 'Tab' });
    expect(stage.turn).toHaveBeenCalledTimes(1);

    await wrapper.get('input[value="compared"]').setValue();
    await vi.waitFor(() => expect(wrapper.text()).toContain('7.7 cm³'), PATIENCE);
    expect(vi.mocked(compare).mock.calls[0]?.[1].url).toMatch(/arm\/versions\/1\/content$/);
    expect(wrapper.text()).toContain('35.3 cm³ → 39.9 cm³');
    expect(wrapper.text()).toContain('unchanged');
    // Its picture is up to date: nothing is drawn, and a comparison never is.
    expect(stage.snapshot).not.toHaveBeenCalled();
  });

  it('is seen when it is compared before it is there', async () => {
    let arrive = (): void => undefined;
    const late = new Promise<void>((resolve) => (arrive = resolve));
    vi.mocked(load).mockImplementation(async () => {
      await late;
      return { ...surface, shape: SHAPE };
    });
    serve({ 'GET /projects/p1': project(ARM) });
    await router.push('/projects/p1');
    const wrapper = await open(ProjectView);
    await vi.waitFor(() => expect(load).toHaveBeenCalled(), PATIENCE);
    await wrapper.get('input[value="compared"]').setValue();
    arrive();
    await vi.waitFor(() => expect(stage.set).toHaveBeenCalledTimes(2), PATIENCE);
    // The camera goes to the object first, and stays there for the comparison.
    expect(stage.set.mock.calls.map(([, options]) => (options as { keepView: boolean }).keepView)).toEqual([false, true]);
  });

  it('takes the whole screen, and gives it back', async () => {
    const { wrapper } = await show([ARM]);
    await vi.waitFor(() => expect(wrapper.find('canvas').exists()).toBe(true), PATIENCE);
    const touch = (type: string, clientX: number) => {
      const event = new MouseEvent(type, { clientX, clientY: 50, bubbles: true });
      Object.assign(event, { pointerType: 'touch', isPrimary: true });
      wrapper.get('canvas').element.dispatchEvent(event);
    };
    // Turning the object is not a tap.
    touch('pointerdown', 50);
    touch('pointerup', 150);
    await flushPromises();
    expect(router.currentRoute.value.query.view).toBeUndefined();
    touch('pointerdown', 50);
    touch('pointerup', 52);
    await vi.waitFor(() => expect(page.get('[role="dialog"]').text()).toContain('pinch or use the wheel'), PATIENCE);
    expect(stage.setFree).toHaveBeenLastCalledWith(true);
    // Comparing goes on from there.
    await page.get('[role="dialog"] input[value="compared"]').setValue();
    await vi.waitFor(() => expect(compare).toHaveBeenCalled(), PATIENCE);
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(false), PATIENCE);
    expect(stage.setFree).toHaveBeenLastCalledWith(false);
  });

  /** The list of the other versions, once its arrow is pressed: next to the object, or on the whole screen. */
  const others = async (within: { find: (selector: string) => DOMWrapper<Element> }) => {
    await within.find('[aria-label="Choose the version to compare with"]').trigger('keydown', { key: 'Enter' });
    await flushPromises();
    return page.findAll('[role="menuitemradio"]');
  };
  const LONG = { ...ARM, versions: [version(1, { comment: 'First try.' }), version(2), version(3), version(4)] };
  const compared = () => vi.mocked(compare).mock.calls.at(-1)?.[1].url.match(/versions\/(\d)/)?.[1];

  it('is compared with any older version', async () => {
    const { wrapper } = await show([LONG]);
    await vi.waitFor(() => expect(wrapper.find('canvas').exists()).toBe(true), PATIENCE);
    // The one just before is still a click away.
    await wrapper.get('input[value="compared"]').setValue();
    await vi.waitFor(() => expect(wrapper.text()).toContain('7.7 cm³'), PATIENCE);
    expect(compared()).toBe('3');
    const lines = await others(wrapper);
    expect(lines.map((one) => one.text().replace(/\s+/g, ' '))).toEqual(['Version 3 Dec 23, 2026', 'Version 2 Dec 22, 2026', 'Version 1 Dec 21, 2026First try.']);
    expect(lines.map((one) => one.attributes('aria-checked'))).toEqual(['true', 'false', 'false']);
    expect(lines.every((one) => one.find('img').exists())).toBe(true);
    let answer = (): void => undefined;
    const found = await vi.mocked(compare).getMockImplementation()?.({ url: '', format: 'stl' }, { url: '', format: 'stl' }, () => undefined);
    vi.mocked(compare).mockImplementation(() => new Promise((done) => (answer = () => done({ ...found, added: 1200 } as never))));
    await lines[2]?.trigger('click');
    await vi.waitFor(() => expect(compared()).toBe('1'), PATIENCE);
    expect(wrapper.text()).toContain('Compared with v1');
    // Nothing is left of the other comparison while this one is worked out.
    expect(wrapper.text()).not.toContain('7.7 cm³');
    answer();
    await vi.waitFor(() => expect(wrapper.text()).toContain('1.2 cm³'), PATIENCE);
    // It is still that one after a look at the object alone, and the last one for another version.
    await wrapper.get('input[value="alone"]').setValue();
    await wrapper.get('input[value="compared"]').setValue();
    await vi.waitFor(() => expect(compared()).toBe('1'), PATIENCE);
    await wrapper.findAll('button').find((one) => one.text().startsWith('Version 3'))?.trigger('click');
    await flushPromises();
    expect(wrapper.get<HTMLInputElement>('input[value="alone"]').element.checked).toBe(true);
    expect(wrapper.text()).toContain('Compared with v2');
  });

  it('has no list when there is a single other version, nor a comparison with a newer one', async () => {
    const { wrapper } = await show([ARM]);
    expect(wrapper.text()).toContain('Compared with v1');
    expect(wrapper.find('[aria-label="Choose the version to compare with"]').exists()).toBe(false);
    await wrapper.findAll('button').find((one) => one.text().startsWith('Version 1'))?.trigger('click');
    await flushPromises();
    expect(wrapper.text()).not.toContain('Compared with');
  });

  it('is compared from the list on the whole screen, where Escape closes the list first', async () => {
    const { wrapper } = await show([LONG]);
    await vi.waitFor(() => expect(wrapper.find('canvas').exists()).toBe(true), PATIENCE);
    await click('Enlarge');
    const whole = () => page.find('[role="dialog"]');
    await vi.waitFor(() => expect(whole().exists()).toBe(true), PATIENCE);
    expect((await others(whole())).length).toBe(3);
    // In the window: what is behind it is out of reach.
    expect(whole().findAll('[role="menuitemradio"]')).toHaveLength(3);
    const escape = (target: EventTarget | null) => target?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    escape(document.activeElement);
    await flushPromises();
    expect(page.findAll('[role="menuitemradio"]')).toHaveLength(0);
    expect(whole().exists()).toBe(true);
    await (await others(whole()))[1]?.trigger('click');
    await vi.waitFor(() => expect(compared()).toBe('2'), PATIENCE);
    escape(document);
    await vi.waitFor(() => expect(whole().exists()).toBe(false), PATIENCE);
  });

  it('stays on screen when the comparison does not finish', async () => {
    vi.mocked(compare).mockRejectedValueOnce(new Error('no news'));
    const { wrapper } = await show([ARM]);
    await vi.waitFor(() => expect(wrapper.find('canvas').exists()).toBe(true), PATIENCE);
    await wrapper.get('input[value="compared"]').setValue();
    await vi.waitFor(() => expect(wrapper.text()).toContain('did not finish'), PATIENCE);
    expect(wrapper.find('canvas').exists()).toBe(true);
    await click('Try again');
    await vi.waitFor(() => expect(wrapper.text()).toContain('7.7 cm³'), PATIENCE);
  });

  it('names the version whose file the server does not give', async () => {
    const at = (number: number) => `/api/v1/projects/p1/files/arm/versions/${number}/content`;
    vi.mocked(compare).mockRejectedValueOnce(new Refused(at(1), 404, 'file_missing'));
    const { wrapper } = await show([ARM]);
    await vi.waitFor(() => expect(wrapper.find('canvas').exists()).toBe(true), PATIENCE);
    await wrapper.get('input[value="compared"]').setValue();
    await vi.waitFor(() => expect(wrapper.text()).toContain('The file of version 1 is not in the library any more.'), PATIENCE);
    expect(wrapper.text()).not.toContain('on this device');
    // The one on screen comes from its light copy, which says nothing of its file.
    vi.mocked(compare).mockRejectedValueOnce(new Refused(at(2), 503, 'library_unavailable'));
    await click('Try again');
    await vi.waitFor(() => expect(wrapper.text()).toContain('could not give the file of version 2'), PATIENCE);
    await click('Try again');
    await vi.waitFor(() => expect(wrapper.text()).toContain('7.7 cm³'), PATIENCE);
  });

  it.each([
    [new Refused('/arm', 404, 'file_missing'), 'This file is not in the library any more.'],
    [new Refused('/arm', 502), 'This object cannot be shown here.'],
    [new Error('no news'), 'This object cannot be shown here.'],
  ])('says why it is not there: %s', async (problem, text) => {
    vi.mocked(load).mockRejectedValue(problem);
    const { wrapper } = await show([ARM], { 'GET /session': signedIn(), 'POST /logs': undefined });
    await vi.waitFor(() => expect(wrapper.text()).toContain(text), PATIENCE);
  });

  it('gets a picture the first time, and another one with its colour', async () => {
    const naked = { ...ARM, versions: [version(1, { picture: null, shape: null })] };
    const drawn = { ...ARM, versions: [version(1)] };
    const requests = serve({
      'GET /projects/p1': project(naked),
      'PUT /projects/p1/files/arm/versions/1/picture': drawn,
      'PUT /projects/p1/files/arm/color': { ...drawn, color: '#b3202c' },
    });
    await router.push('/projects/p1');
    const wrapper = await open(ProjectView);
    const times = (route: string) => requests.filter((one) => one.route.endsWith(route)).length;
    await vi.waitFor(() => expect(times('/picture')).toBe(1), PATIENCE);
    await vi.waitFor(() => expect(wrapper.text()).toContain('72 x 44 x 64 mm'), PATIENCE);

    await click('Change');
    await page.get('input[value="#b3202c"]').setValue();
    await page.get('[role="dialog"] form').trigger('submit');
    await vi.waitFor(() => expect(times('/picture')).toBe(2), PATIENCE);
    expect(requests.find(({ route }) => route.endsWith('/color'))?.body).toEqual({ color: '#b3202c' });
  });

  it('leaves a light copy of each plate when it is large, once', async () => {
    const details = PLATE.versions[0]?.details;
    if (!details) throw new Error('unreachable');
    const plates = [plate(1), plate(2), plate(3)];
    const large = (light: number[]) => ({ ...ARM, name: 'game.3mf', versions: [version(1, { size: 50_000_000, light, details: { ...details, plates } })] });
    let light = [3];
    const copy = new Uint8Array([1, 2, 3]);
    vi.mocked(load).mockResolvedValue({ ...surface, shape: SHAPE, light: copy });
    vi.mocked(prepare).mockResolvedValue(copy);
    const requests = serve({
      'GET /projects/p1': project(large(light)),
      'PUT /projects/p1/files/arm/versions/1/light': () => large((light = [...light, 1])),
    });
    await router.push('/projects/p1');
    await open(ProjectView);
    const sent = () => requests.filter(({ route }) => route.endsWith('/light'));
    await vi.waitFor(() => expect(sent()).toHaveLength(2), PATIENCE);
    // The third plate has one already.
    expect(vi.mocked(prepare).mock.calls.map(([source]) => source.plate)).toEqual([2]);
    // Keeping it draws nothing again.
    await flushPromises();
    expect(load).toHaveBeenCalledTimes(1);
    expect(stage.set).toHaveBeenCalledTimes(1);
  });

  it('is loaded from its light copy, whatever its size', async () => {
    const heavy = { ...ARM, versions: [version(1, { size: 80_000_000, light: [0] })] };
    await show([heavy]);
    await vi.waitFor(() => expect(load).toHaveBeenCalled(), PATIENCE);
    expect(vi.mocked(load).mock.calls[0]?.[0].light).toMatch(/arm\/versions\/1\/light\?plate=0$/);
  });

  it('keeps a version that came while its picture was on its way', async () => {
    // The first look finds a file that is still being read, so that the page looks again.
    const before = { ...ARM, versions: [version(1, { picture: null, shape: null, analysis: 'pending' })] };
    const after = { ...ARM, versions: [version(1, { picture: null, shape: null }), version(2)] };
    let answer: (file: ProjectFile) => void = () => undefined;
    const late = new Promise<ProjectFile>((resolve) => (answer = resolve));
    let looks = 0;
    const { wrapper, requests } = await show([before], {
      'GET /projects/p1': () => project((looks += 1) > 1 ? after : before),
      'PUT /projects/p1/files/arm/versions/1/picture': () => late,
    });
    await vi.waitFor(() => expect(requests.some(({ route }) => route.endsWith('/1/picture'))).toBe(true), PATIENCE);
    await vi.waitFor(() => expect(wrapper.text()).toContain('arm.stl, v2'), PATIENCE);
    // Written before the second version was there.
    answer({ ...ARM, versions: [version(1)] });
    await flushPromises();
    expect(wrapper.text()).toContain('arm.stl, v2');
    expect(wrapper.get('.band').text()).toContain('Version 1');
    expect(wrapper.get('.band').html()).toContain('/arm/versions/1/picture?tag=t1');
  });

  it('gives its picture to its own project, even when the page shows another one by then', async () => {
    let finish: () => void = () => undefined;
    const drawing = new Promise<void>((resolve) => (finish = resolve));
    stage.snapshot.mockImplementationOnce(async () => {
      await drawing;
      return { image: 'drawn' as unknown as Blob, scale: 0.25 };
    });
    const naked = { ...ARM, versions: [version(1, { picture: null, shape: null })] };
    const { wrapper, requests } = await show([naked], {
      'GET /projects/p2': { ...project(), id: 'p2', title: 'Desk lamp' },
      'PUT /projects/p1/files/arm/versions/1/picture': { ...ARM, versions: [version(1)] },
    });
    await vi.waitFor(() => expect(stage.snapshot).toHaveBeenCalled(), PATIENCE);
    await router.push('/projects/p2');
    await vi.waitFor(() => expect(wrapper.text()).toContain('Desk lamp'), PATIENCE);
    finish();
    await flushPromises();
    const sent = requests.filter(({ route }) => route.endsWith('/picture')).map(({ route }) => route);
    expect(sent).toEqual(['PUT /projects/p1/files/arm/versions/1/picture']);
    expect(wrapper.text()).not.toContain('arm.stl');
  });

  it('is laid on another side at once, and its picture follows', async () => {
    let side = 0;
    const lying = () => ({ ...ARM, versions: [version(1, { side, picture: { width: 4, height: 3, scale: 0.25, color: '#e8e6e0', side: 0, tag: 't1' } })] });
    vi.mocked(load).mockResolvedValue({ ...surface, shape: { x: 60, y: 7, z: 16, volume: 100 } });
    const requests = serve({
      'GET /projects/p1': project(lying()),
      'PUT /projects/p1/files/arm/versions/1/side': (body: { side: number }) => {
        ({ side } = body);
        return lying();
      },
      'PUT /projects/p1/files/arm/versions/1/picture': () => lying(),
    });
    await router.push('/projects/p1');
    const wrapper = await open(ProjectView);
    await vi.waitFor(() => expect(wrapper.text()).toContain('60 x 7 x 16 mm'), PATIENCE);
    const drawings = () => requests.filter(({ route }) => route.endsWith('/picture')).length;
    expect(wrapper.text()).not.toContain('As in the file');
    await click('Lay it down');
    await vi.waitFor(() => expect(wrapper.text()).toContain('60 x 16 x 7 mm'), PATIENCE);
    await vi.waitFor(() => expect(drawings()).toBe(1), PATIENCE);
    // The file is not sent again: the page has it.
    expect(vi.mocked(load).mock.calls.every(([source]) => source.url.endsWith('/content'))).toBe(true);
    expect(wrapper.text()).toContain('Another side');
    await click('As in the file');
    await vi.waitFor(() => expect(wrapper.text()).toContain('60 x 7 x 16 mm'), PATIENCE);
    expect(requests.filter(({ route }) => route.endsWith('/side')).map(({ body }) => body)).toEqual([{ side: 1 }, { side: 0 }]);
  });

  it('says when only its colours changed, and keeps them on screen', async () => {
    const unchanged = { marks: new Uint8Array(3), current: surface, gone: surface, added: 0, removed: 0, before: SHAPE, after: SHAPE, same: true };
    vi.mocked(load).mockResolvedValue({ ...surface, shape: SHAPE, colors: new Uint8Array(12) });
    vi.mocked(compare).mockResolvedValue({ ...unchanged, recolored: true });
    const { wrapper } = await show([{ ...ARM, versions: [version(1), version(2, { side: 1 })] }]);
    await vi.waitFor(() => expect(wrapper.find('canvas').exists()).toBe(true), PATIENCE);
    await wrapper.get('input[value="compared"]').setValue();
    await vi.waitFor(() => expect(wrapper.text()).toContain('only its colours changed'), PATIENCE);
    // Each version as it lies.
    expect(vi.mocked(compare).mock.calls.at(-1)?.slice(0, 2)).toMatchObject([{ side: 1 }, { side: 0 }]);
    // What is on screen is the object with its colours, and not one painted for a comparison.
    expect(stage.set.mock.calls.every(([object]) => (object as { colors?: Uint8Array }).colors)).toBe(true);

    await wrapper.get('input[value="alone"]').setValue();
    vi.mocked(compare).mockResolvedValue({ ...unchanged, recolored: false });
    await wrapper.get('input[value="compared"]').setValue();
    await vi.waitFor(() => expect(wrapper.text()).toContain('The shape is exactly the same.'), PATIENCE);

    await wrapper.get('input[value="alone"]').setValue();
    vi.mocked(compare).mockResolvedValue({ ...unchanged, same: false, added: 7700, recolored: true });
    await wrapper.get('input[value="compared"]').setValue();
    await vi.waitFor(() => expect(wrapper.text()).toContain('Some colours changed as well.'), PATIENCE);
  });

  it('says when its file lost its colours, whose preview still shows them', async () => {
    // As a CAD program writes it: a picture, and nothing about plates nor filaments.
    const bare = plate(1, { seconds: null, grams: null, layers: null, objects: [], filaments: [] });
    const details = { slicer: null, printer: null, nozzle: null, layer_height: null, plates: [bare], bed: [], personal: [], variants: [], photos: 0 };
    const cad = { ...ARM, name: 'rug.3MF', versions: [version(1, { details })] };
    const { wrapper } = await show([cad]);
    await vi.waitFor(() => expect(wrapper.text()).toContain('does not hold the colours of its object'), PATIENCE);
    const preview = wrapper.get('[aria-label="Preview held by the file"]');
    expect(preview.get('img').attributes('src')).toContain('/arm/versions/1/picture?plate=1');
    expect(wrapper.text()).not.toContain('Plate 1');

    // One colour for the whole object is a colour, and a slicer has plates.
    wrapper.unmount();
    vi.mocked(load).mockResolvedValue({ ...surface, shape: SHAPE, color: '#b3202c' });
    const again = await show([cad]);
    await vi.waitFor(() => expect(again.wrapper.text()).toContain('Colour'), PATIENCE);
    expect(again.wrapper.text()).not.toContain('does not hold the colours');
  });

  it('stands for its project when it was chosen, and opens first', async () => {
    const naked = version(1, { picture: null, shape: null });
    const lid = { ...ARM, id: 'lid', name: 'lid.stl', versions: [naked] };
    const readme = { ...ARM, id: 'readme', name: 'readme.txt', role: 'other' as const, versions: [naked] };
    const photo = { id: 'front', caption: '', width: 4, height: 3, framing: 50, print_id: null };
    const whole = { ...project(readme, PLATE, lid, ARM), photos: [photo] };
    const sent: unknown[] = [];
    const { wrapper } = await show([ARM], {
      'GET /projects/p1': whole,
      'PUT /projects/p1/cover': (body: { item_id: string | null }) => {
        sent.push(body.item_id);
        return { ...whole, cover: body.item_id };
      },
      'PUT /projects/p1/files/lid/versions/1/picture': { ...lid, versions: [version(1)] },
    });
    const choose = async () => {
      await wrapper.get('[aria-label="Project actions"]').trigger('click');
      await vi.waitFor(() => expect(page.find('[role="menuitem"]').exists()).toBe(true), PATIENCE);
      const item = page.findAll('[role="menuitem"]').find((one) => one.text() === 'Choose its picture');
      await item?.trigger('click');
      await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true), PATIENCE);
      return page.get('[role="dialog"]');
    };
    let dialog = await choose();
    // Objects, plates, then photos. A text has nothing to show.
    expect(dialog.findAll('label').map((one) => one.text())).toEqual(['lid.stl', 'arm.stl', 'plate.gcode.3mf', 'Photo']);
    const checked = () => (dialog.get('input:checked').element as HTMLInputElement).value;
    expect(checked()).toBe('arm');
    expect(dialog.text()).not.toContain('Automatic');

    // Nobody opened this one yet: it is opened, which draws it.
    await dialog.get('input[value="lid"]').setValue();
    await dialog.get('form').trigger('submit');
    await vi.waitFor(() => expect(router.currentRoute.value.query.file).toBe('lid'), PATIENCE);
    expect(wrapper.text()).toContain('lid.stl, v1');

    dialog = await choose();
    expect(checked()).toBe('lid');
    await click('Automatic');
    expect(sent).toEqual(['lid', null]);
  });

  it('offers a choice as soon as a 3MF brings one photo', async () => {
    const offered = async (photos: number) => {
      const bare = sliced(1, { details: { plates: [], bed: [], personal: [], variants: [], photos } });
      const { wrapper } = await show([{ ...PLATE, name: 'man.gcode', versions: [bare] }]);
      await wrapper.get('[aria-label="Project actions"]').trigger('click');
      await vi.waitFor(() => expect(page.find('[role="menuitem"]').exists()).toBe(true), PATIENCE);
      const items = page.findAll('[role="menuitem"]').map((one) => one.text());
      wrapper.unmount();
      return items.includes('Choose its picture');
    };
    expect(await offered(0)).toBe(false);
    expect(await offered(1)).toBe(true);
  });

  it('gives its photos to the project that wants one', async () => {
    const details = PLATE.versions[0]?.details;
    if (!details) throw new Error('unreachable');
    const man = {
      ...PLATE, id: 'man', name: 'man.3mf',
      // The last version that has some. Nothing says that a newer one is without them on purpose.
      versions: [sliced(1, { details: { ...details, photos: 9 } }), sliced(2, { details: { ...details, photos: 2 } }), sliced(3)],
    };
    const taken = { id: 'taken', caption: 'man', width: 3, height: 4, framing: 50, print_id: null };
    // Alone in its project: there is a choice all the same.
    const { requests } = await show([man], {
      'POST /projects/p1/files/man/versions/2/photos/2': taken,
      'PUT /projects/p1/cover': { ...project(man), cover: 'taken', photos: [taken] },
      'PATCH /projects/p1/photos/taken': taken,
    });
    const open = async () => {
      await page.get('[aria-label="Project actions"]').trigger('click');
      await vi.waitFor(() => expect(page.find('[role="menuitem"]').exists()).toBe(true), PATIENCE);
      await page.findAll('[role="menuitem"]').find((one) => one.text() === 'Choose its picture')?.trigger('click');
      await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true), PATIENCE);
      return page.get('[role="dialog"]');
    };
    const dialog = await open();
    // Only the file that brings some has a part of its own.
    expect(dialog.findAll('legend').map((one) => one.text())).toEqual(['Picture of the project', 'Photos in man.3mf']);
    const [, brought] = dialog.findAll('fieldset');
    if (!brought) throw new Error('unreachable');
    expect(brought.findAll('label').map((one) => one.text())).toEqual(['Photo 1', 'Photo 2']);
    expect(brought.findAll('img').map((one) => one.attributes('src'))).toEqual(
      [1, 2].map((photo) => `/api/v1/projects/p1/files/man/versions/2/picture?photo=${photo}`),
    );
    await brought.findAll('input')[1]?.setValue();
    await dialog.get('form').trigger('submit');
    await vi.waitFor(() => expect(page.find('[role="slider"]').exists()).toBe(true), PATIENCE);
    // The page reads again and draws the last version in its own time.
    const own = (route: string) => route.startsWith('GET ') || route.endsWith('/picture');
    const written = () => requests.filter(({ route }) => !own(route)).map(({ route, body }) => [route, body]);
    // It joins the photos of the project first, and stands for it as one of them.
    expect(written()).toEqual([
      ['POST /projects/p1/files/man/versions/2/photos/2', undefined],
      ['PUT /projects/p1/cover', { item_id: 'taken' }],
    ]);
    // Lists cut a photo that stands upright: which part they show is asked at once.
    const photo = page.get('[role="dialog"]');
    expect(photo.get('h2').text()).toBe('man');
    await photo.get('[role="slider"]').trigger('keydown', { key: 'Home' });
    await photo.get('form').trigger('submit');
    await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(false), PATIENCE);
    expect(written().at(-1)).toEqual(['PATCH /projects/p1/photos/taken', { caption: 'man', framing: 0 }]);
  });

  it('shows its picture and how far it is while it loads', async () => {
    let tell: ((share: number) => void) | undefined;
    vi.mocked(load).mockImplementation((_source, told) => {
      tell = told;
      return new Promise(() => undefined);
    });
    serve({ 'GET /projects/p1': project(ARM) });
    await router.push('/projects/p1');
    const wrapper = await open(ProjectView);
    await vi.waitFor(() => expect(tell).toBeDefined(), PATIENCE);
    expect(wrapper.get('.waiting img').attributes('src')).toContain('/arm/versions/2/picture?tag=t2');
    tell?.(0.42);
    await flushPromises();
    expect(wrapper.text()).toContain('Loading the object, 42 %');
  });

  it('is replaced by its picture when it cannot be shown', async () => {
    vi.mocked(load).mockRejectedValue(new Error('unreadable'));
    const { wrapper } = await show([ARM]);
    await vi.waitFor(() => expect(wrapper.text()).toContain('cannot be shown here'), PATIENCE);
    expect(wrapper.get('.object img').attributes('src')).toContain('/arm/versions/2/picture?tag=t2');
  });

  it('waits for a click when it is large', async () => {
    const heavy = { ...ARM, versions: [version(1, { size: 80_000_000 })] };
    const { wrapper } = await show([heavy]);
    expect(load).not.toHaveBeenCalled();
    await click('Show the object (80 MB)');
    await vi.waitFor(() => expect(wrapper.find('canvas').exists()).toBe(true), PATIENCE);
  });
});

describe('a sliced file', () => {
  it('says how long it takes and what it needs', async () => {
    const { wrapper } = await show([PLATE]);
    for (const text of ['2 h 36 min', '41 g', 'Snapmaker U1', '0.2 mm', 'OrcaSlicer 2.5', 'Plate 1']) {
      expect(wrapper.text()).toContain(text);
    }
    expect(wrapper.text()).toContain('an account identifier, folders of your computer');
    expect(wrapper.get('.object img').attributes('src')).toContain('picture?plate=1');
    expect(wrapper.find('canvas').exists()).toBe(false);
  });

  it('is read in the background', async () => {
    let looks = 0;
    const waiting = { ...PLATE, versions: [sliced(3, { analysis: 'pending', details: null })] };
    const { wrapper } = await show([], {
      'GET /projects/p1': () => project((looks += 1) === 1 ? waiting : PLATE),
    });
    expect(wrapper.text()).toContain('being read');
    await vi.waitFor(() => expect(wrapper.text()).toContain('2 h 36 min'), PATIENCE);
  });

  it('says when the disk did not give it, and does not ask without end', async () => {
    let looks = 0;
    const away = { ...PLATE, versions: [sliced(3, { analysis: 'away' })] };
    const { wrapper } = await show([], {
      'GET /projects/p1': () => {
        looks += 1;
        return project(away);
      },
    });
    // What was known of it stays.
    expect(wrapper.text()).toContain('2 h 36 min');
    expect(wrapper.text()).toContain('Slicebook tries again by itself');
    await new Promise((resolve) => setTimeout(resolve, 1700));
    expect(looks).toBe(1);
  });

  it('shows what changed since the version before', async () => {
    const before = sliced(2);
    if (before.details) before.details = { ...before.details, layer_height: 0.28, plates: [plate(1, { seconds: 7200 })] };
    const { wrapper } = await show([{ ...PLATE, versions: [before, sliced(3)] }]);
    await wrapper.get('input[value="compared"]').setValue();
    expect(wrapper.text()).toContain('2 h 00 min → 2 h 36 min');
    expect(wrapper.text()).toContain('0.28 mm → 0.2 mm');
    expect(compare).not.toHaveBeenCalled();
  });

  it('is compared with the version that one picks, without pictures when none has one', async () => {
    const timed = (number: number, seconds: number) => {
      const one = sliced(number);
      return { ...one, details: one.details && { ...one.details, plates: [plate(1, { seconds, picture: false })] } };
    };
    const { wrapper } = await show([{ ...PLATE, versions: [timed(1, 3600), timed(2, 7200), timed(3, 9360)] }]);
    await wrapper.get('[aria-label="Choose the version to compare with"]').trigger('keydown', { key: 'Enter' });
    await flushPromises();
    const lines = page.findAll('[role="menuitemradio"]');
    expect(lines.some((one) => one.find('.picture').exists())).toBe(false);
    await lines[1]?.trigger('click');
    await flushPromises();
    expect(wrapper.text()).toContain('1 h 00 min → 2 h 36 min');
  });

  it('is tied to what it was made from', async () => {
    const tied = { ...PLATE, versions: [sliced(3, { sources: [{ file_id: 'arm', number: 2 }] })] };
    const { wrapper, requests } = await show([PLATE, ARM], {
      'PUT /projects/p1/files/plate/versions/3/sources': tied,
    });
    await click('Say which');
    // Its name is on the plate.
    expect(page.get('[role="dialog"]').text()).toContain('Check before saving');
    await page.get('[role="dialog"] form').trigger('submit');
    await flushPromises();
    expect(requests.at(-1)?.body).toEqual({ sources: [{ file_id: 'arm', number: 2 }] });
    await click('arm.stl, v2');
    expect(wrapper.get('h2').text()).toBe('arm.stl, v2');
    expect(wrapper.text()).toContain('Used inplate.gcode.3mf, v3');
  });

  it('of a CAD program shows its preview, what it says, and the exports it gave', async () => {
    const bare = plate(1, { seconds: null, grams: null, layers: null, objects: [], filaments: [] });
    const details = {
      slicer: null, printer: null, nozzle: null, layer_height: null, plates: [bare], bed: [], personal: ['author' as const],
      program: 'SolidWorks 2023', material: 'POLYURETHANE', mass: 498.74, variant: 'Runway 09', variants: ['Runway 05', 'Runway 09'], photos: 0,
    };
    const source: ProjectFile = {
      id: 'cad', name: 'arm.SLDPRT', role: 'source', color: null, cleaned: false, good: null, quantity: 1, yields: 1,
      versions: [version(1, { details, shape: null, picture: null, created_at: '2026-12-20T18:00:00Z' })],
    };
    const tied = { ...ARM, versions: [version(1), version(2, { sources: [{ file_id: 'cad', number: 1 }] })] };
    const { wrapper, requests } = await show([ARM, source], { 'PUT /projects/p1/files/arm/versions/2/sources': tied });
    // A mesh may come from it: they have the same name.
    await click('Say which');
    const dialog = page.get('[role="dialog"]');
    expect(dialog.text()).toContain('both have the same name');
    expect(dialog.findAll('option').map((one) => one.text())).toEqual(['Not from this one', 'v1']);
    await dialog.get('form').trigger('submit');
    await flushPromises();
    expect(requests.at(-1)?.body).toEqual({ sources: [{ file_id: 'cad', number: 1 }] });

    await click('arm.SLDPRT, v1');
    for (const text of ['Made withSolidWorks 2023', 'Variant saved lastRunway 09', 'MaterialPOLYURETHANE', 'Mass by design499 g', '2 variants in this file', 'Used inarm.stl, v2']) {
      expect(wrapper.text()).toContain(text);
    }
    // Its preview takes the place of the object, once.
    expect(wrapper.get('.object img').attributes('src')).toContain('/cad/versions/1/picture?plate=1');
    expect(wrapper.find('.plates').exists()).toBe(false);
    // Nothing can take the name out of it.
    await wrapper.get('[aria-label="Help: Personal information"]').trigger('click');
    await vi.waitFor(() => expect(page.text()).toContain('cannot be removed without damaging the file'), PATIENCE);
    // It is at the start: nothing is asked about where it comes from.
    expect(wrapper.text()).not.toContain('Say which');
  });

  it('shows on each plate the picture that the slicer drew of it', async () => {
    const details = PLATE.versions[0]?.details;
    if (!details) throw new Error('unreachable');
    const plates = [plate(1), plate(2), plate(3, { picture: false })];
    // The object has a picture too: it holds the three plates, and stands for none of them.
    const { picture } = version(1);
    const { wrapper } = await show([{ ...PLATE, name: 'project.3mf', versions: [sliced(3, { picture, details: { ...details, plates } })] }]);
    const [first, second, third] = wrapper.findAll('.plates button');
    expect(first?.get('img').attributes('src')).toBe('/api/v1/projects/p1/files/plate/versions/3/picture?plate=1');
    expect(second?.get('img').attributes('src')).toBe('/api/v1/projects/p1/files/plate/versions/3/picture?plate=2');
    expect(third?.find('img').exists()).toBe(false);
  });

  it('shows its object on its only plate, when no slicer drew it', async () => {
    const details = PLATE.versions[0]?.details;
    if (!details) throw new Error('unreachable');
    const undrawn = { ...details, plates: [plate(1, { picture: false })] };
    const of = (more: Partial<Version>) => ({ ...PLATE, name: 'project.3mf', versions: [sliced(3, { details: undrawn, ...more })] });
    const { wrapper } = await show([of({ picture: version(3).picture })]);
    expect(wrapper.get('.plates img').attributes('src')).toBe('/api/v1/projects/p1/files/plate/versions/3/picture?tag=t3');
    wrapper.unmount();
    // Nobody opened it yet: the empty plate.
    const { wrapper: other } = await show([of({ picture: null })]);
    expect(other.find('.plates button').exists()).toBe(true);
    expect(other.find('.plates img').exists()).toBe(false);
  });

  it('shows its other plates', async () => {
    const details = PLATE.versions[0]?.details;
    if (!details) throw new Error('unreachable');
    const planned = ['#d9dfe5', '#e72f1d'].map((color) => ({ type: 'PLA', color, grams: null, metres: null }));
    const plates = [
      plate(1),
      plate(2, { name: 'Feet', seconds: null, grams: null, filaments: [], picture: false }),
      plate(3, { seconds: null, grams: null, filaments: planned }),
    ];
    const several = { ...PLATE, name: 'project.3mf', versions: [sliced(3, { details: { ...details, plates } })] };
    const { wrapper } = await show([several], {
      'PUT /projects/p1/files/plate/versions/3/picture': several,
    });
    await vi.waitFor(() => expect(vi.mocked(load).mock.calls.at(-1)?.[0].plate).toBe(1), PATIENCE);
    const [first, second, third] = wrapper.findAll('.plates button');
    expect(first?.text()).toBe('Plate 12 h 36 min, 41 g, PETG');
    expect(second?.text()).toBe('Plate 2, FeetArm.stl');
    // Not sliced yet: what is on it, then the filaments it needs, without a weight.
    expect(third?.findAll('.muted').map((one) => one.text())).toEqual(['Arm.stl', 'PLA']);
    expect(third?.findAll('.colors span')).toHaveLength(2);
    await second?.trigger('click');
    await vi.waitFor(() => expect(vi.mocked(load).mock.calls.at(-1)?.[0].plate).toBe(2), PATIENCE);
  });
});

describe('the library', () => {
  const summary = (id: string, scale: number) => ({
    id, title: id, status: 'active', role: 'owner', updated_at: '2026-12-21T18:00:00Z',
    files: 1, version: 1, cover: null,
    object: { file_id: 'f', number: 1, plate: null, picture: { width: 800, height: 600, scale, color: '#e8e6e0', tag: 'x' } },
  });

  it('keeps objects at the same scale until someone prefers them large', async () => {
    vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(200);
    serve({ 'GET /projects': [summary('vase', 0.4), summary('clip', 0.1)] });
    const wrapper = await open(LibraryView);
    const widths = () => wrapper.findAll('li img').map((image) => (image.element as HTMLElement).style.width);
    expect(widths()).toEqual(['100%', '25%']);
    // 320 mm take 200 pixels: 100 mm take 62.
    await vi.waitFor(() => expect(wrapper.text()).toContain('100 mm'), PATIENCE);
    await wrapper.get('input[value="fitted"]').setValue();
    expect(widths()).toEqual(['100%', '100%']);
    expect(localStorage.getItem('slicebook.scale')).toBe('fitted');
  });

  it('explains what went wrong', async () => {
    serve({ 'GET /projects': fail(503, 'unavailable') });
    expect((await open(LibraryView)).text()).toContain('database');
  });
});
