// The files of the pretend browser cannot be sent, those of Node can.
// @ts-expect-error - the types of Node are not loaded, so that the interface never uses them
import { Blob as SendableBlob } from 'node:buffer';

import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Place, ProjectSummary, WaitingFile } from '@/api/client';
import { takeShared, watchShared } from '@/shared';
import { useSession } from '@/stores/session';
import { useWaiting } from '@/stores/waiting';
import { load } from '@/three/reader';
import { Stage } from '@/three/stage';
import HomeView from '@/views/HomeView.vue';

import { agree, fail, open, serve, signedIn } from './server';

// What draws needs a graphics card: the end-to-end tests cover it.
vi.mock('@/three/reader', () => ({ load: vi.fn(), compare: vi.fn(), prepare: vi.fn() }));
vi.mock('@/three/stage', () => ({ Stage: vi.fn() }));

const Blob = SendableBlob as typeof globalThis.Blob;
const file = (name: string) => Object.assign(new Blob(['solid']), { name }) as File;
const page = new DOMWrapper(document.body);
const PATIENCE = { timeout: 4000 };

const place = (more: Partial<Place> = {}): Place => ({
  project_id: 'p1', project: 'Lamp', file_id: 'arm', file: 'arm.stl', number: 3, mine: true, ...more,
});
const PICTURE = { width: 800, height: 600, scale: 0.2, color: '#e8e6e0', side: 0, tag: 't1' };
const one = (id: string, more: Partial<WaitingFile> = {}): WaitingFile => ({
  id, name: `${id}.stl`, size: 1_200_000, created_at: '2026-12-24T09:00:00Z', analysis: 'none',
  picture: PICTURE, plate: null, title: id, places: [], known: null, ...more,
});
const project = (title: string, role = 'owner') => ({
  id: title.toLowerCase(), title, description: '', status: 'active', role, tags: [], files: 1, cover: null, prints: 0,
  created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z',
}) as unknown as ProjectSummary;

/** The home page, with files that wait. The list changes as a server would change it. */
async function start(files: WaitingFile[], routes = {}, account = {}) {
  const there = [...files];
  const requests = serve({
    'GET /projects': [project('Lamp'), project('Vase'), project('Other', 'viewer')],
    'GET /recent-files': [], 'GET /waiting': () => [...there], 'HEAD /health': undefined, ...routes,
  });
  const wrapper = await open(HomeView, account);
  await flushPromises();
  const bodies = (route: string) => requests.filter((sent) => sent.route === route).map(({ body }) => body);
  return { wrapper, requests, there, bodies };
}
const section = () => page.findAll('section').find((part) => part.find('h2').exists() && part.get('h2').text() === 'To sort');
const lines = () => section()?.findAll('li') ?? [];
const line = (name: string) => {
  const found = lines().find((part) => part.get('strong').text() === name);
  if (!found) throw new Error(`no line "${name}"`);
  return found;
};
const button = (text: string) =>
  page.findAll('button').find((part) => (part.attributes('aria-label') ?? part.text()) === text);
async function click(text: string): Promise<void> {
  const found = button(text);
  if (!found) throw new Error(`no button "${text}"`);
  await found.trigger('click');
  await flushPromises();
}

describe('files that wait for a project', () => {
  it('take no room when there are none', async () => {
    await start([]);
    expect(section()).toBeUndefined();
  });

  it('go where their name leads, and say where they went', async () => {
    const { bodies, there } = await start([one('arm_v3', { places: [place()] })], {
      'POST /waiting/arm_v3/sort': () => (there.pop(), place()),
    });
    const where = line('arm_v3.stl').get('select');
    expect(line('arm_v3.stl').get('label').text()).toBe('Where arm_v3.stl goes');
    expect(where.element.value).toBe('p1/arm');
    expect(where.findAll('option').map((choice) => choice.text())).toEqual([
      'Version 3 of arm.stl, in Lamp', 'New project, "arm_v3"', 'Lamp', 'Vase',
    ]);
    // One file is sorted with its own button.
    expect(button('Sort all')).toBeUndefined();
    const before = bodies('GET /projects').length;
    await click('Sort: arm_v3.stl');
    expect(bodies('POST /waiting/arm_v3/sort')).toEqual([{ project_id: 'p1', file_id: 'arm' }]);
    expect(line('arm_v3.stl').text()).toContain('Sorted: Lamp, arm.stl, v3');
    expect(line('arm_v3.stl').get('a').attributes('href')).toBe('/projects/p1?file=arm');
    expect(line('arm_v3.stl').find('button').exists()).toBe(false);
    // The rest of the page follows.
    expect(bodies('GET /projects').length).toBe(before + 1);
  });

  it('wait for a choice when their name leads to the project of someone else', async () => {
    const { bodies } = await start(
      [one('arm_v3', { places: [place({ mine: false })] }), one('leg', { places: [place({ mine: false, file_id: null, file: null, number: null })] })],
      { 'POST /waiting/arm_v3/sort': place({ mine: false }) },
    );
    const where = () => line('arm_v3.stl').get('select');
    expect(where().get('option:checked').text()).toBe('Choose where it goes');
    expect(where().findAll('option')[1]?.text()).toBe('Version 3 of arm.stl, in Lamp, made by someone else');
    expect(line('leg.stl').get('select').findAll('option')[1]?.text()).toBe('In Lamp, made by someone else');
    // Nothing goes there with a single click on the whole list.
    expect(button('Sort: arm_v3.stl')?.attributes('disabled')).toBeDefined();
    expect(button('Sort all')).toBeUndefined();
    await where().setValue('p1/arm');
    await flushPromises();
    await click('Sort: arm_v3.stl');
    expect(bodies('POST /waiting/arm_v3/sort')).toEqual([{ project_id: 'p1', file_id: 'arm' }]);
  });

  it('wait for a choice when their name leads to several places', async () => {
    const vase = place({ project_id: 'vase', project: 'Vase', file_id: null, file: null, number: null });
    const { bodies, there } = await start([one('arm', { places: [place(), vase] })], {
      'GET /projects/vase': { files: [] },
      'POST /waiting/arm/sort': vase,
    });
    const where = () => line('arm.stl').get('select');
    expect(where().get('option:checked').text()).toBe('Choose where it goes');
    expect(button('Sort: arm.stl')?.attributes('disabled')).toBeDefined();
    await where().setValue('vase');
    await flushPromises();
    // What the server finds afterwards does not change what someone chose.
    there[0] = one('arm', { places: [place()] });
    await useWaiting().load();
    await flushPromises();
    expect(where().element.value).toBe('vase');
    await click('Sort: arm.stl');
    expect(bodies('POST /waiting/arm/sort')).toEqual([{ project_id: 'vase' }]);
  });

  it('follow what the server finds, until someone chooses', async () => {
    const { there } = await start([one('arm')]);
    expect(line('arm.stl').get('select').element.value).toBe('new');
    there[0] = one('arm', { places: [place()] });
    await useWaiting().load();
    await flushPromises();
    expect(line('arm.stl').get('select').element.value).toBe('p1/arm');
  });

  it('can be a version of a file that has another name', async () => {
    const files = [
      { id: 'a', name: 'elbow.stl', role: 'mesh', versions: [] },
      { id: 'b', name: 'plate.gcode', role: 'sliced', versions: [] },
    ];
    const { bodies } = await start([one('arm')], {
      'GET /projects/lamp': { files }, 'POST /waiting/arm/sort': place(),
    });
    await line('arm.stl').get('select').setValue('lamp');
    await flushPromises();
    const [, becomes] = line('arm.stl').findAll('select');
    expect(becomes?.findAll('option').map((choice) => choice.text())).toEqual(['New file', 'New version of elbow.stl']);
    await becomes?.setValue('a');
    await click('Sort: arm.stl');
    expect(bodies('POST /waiting/arm/sort')).toEqual([{ project_id: 'lamp', file_id: 'a' }]);
  });

  it('must be versions in a project that has their very name', async () => {
    const files = [{ id: 'a', name: 'ARM.stl', role: 'mesh', versions: [] }];
    const { bodies } = await start([one('arm')], { 'GET /projects/lamp': { files }, 'POST /waiting/arm/sort': place() });
    await line('arm.stl').get('select').setValue('lamp');
    await flushPromises();
    const [, becomes] = line('arm.stl').findAll('select');
    expect(becomes?.findAll('option').map((choice) => choice.text())).toEqual(['New version of ARM.stl']);
    await click('Sort: arm.stl');
    expect(bodies('POST /waiting/arm/sort')).toEqual([{ project_id: 'lamp', file_id: 'a' }]);
  });

  it('show three of them, and are sorted together once all are seen', async () => {
    const title = 'Hook';
    const { bodies, there } = await start(
      [one('d', { title }), one('c', { title }), one('b', { places: [place()] }), one('a')],
      {
        'POST /waiting/d/sort': () => (there.shift(), place({ project_id: 'new', project: title })),
        'POST /waiting/c/sort': () => (there.shift(), place({ project_id: 'new', project: title, file: 'c.stl' })),
        'POST /waiting/b/sort': fail(507, 'disk_full'),
        'POST /waiting/a/sort': () => (there.pop(), place()),
      },
    );
    expect(lines()).toHaveLength(3);
    // Nobody sorts what they do not see.
    expect(button('Sort all')).toBeUndefined();
    await click('Show the other one');
    expect(lines()).toHaveLength(4);
    await click('Sort all');
    await flushPromises();
    // The two that have the same title share the project that the first one started.
    expect(bodies('POST /waiting/d/sort')).toEqual([{}]);
    expect(bodies('POST /waiting/c/sort')).toEqual([{ project_id: 'new' }]);
    // One that fails stops nothing.
    expect(line('b.stl').get('[role="alert"]').text()).not.toBe('');
    expect(line('a.stl').text()).toContain('Sorted:');
    expect(lines().map((part) => part.find('select').exists())).toEqual([false, false, true, false]);
  });

  it('are taken away after a yes, for good', async () => {
    const { requests } = await start([one('arm')], { 'DELETE /waiting/arm': undefined });
    await agree(requests, () => click('Take away: arm.stl'), 'erased at once', 'Take away');
    expect(requests.at(-1)?.route).toBe('DELETE /waiting/arm');
    expect(section()).toBeUndefined();
  });

  it('say when they are already in a project', async () => {
    const { requests } = await start([one('arm', { known: place({ number: 2 }) })], { 'DELETE /waiting/arm': undefined });
    expect(line('arm.stl').text()).toContain('You already have it: Lamp, arm.stl, v2');
    expect(line('arm.stl').find('select').exists()).toBe(false);
    expect(button('Sort: arm.stl')).toBeUndefined();
    await agree(requests, () => click('Take away: arm.stl'), 'The same file stays in Lamp', 'Take away');
    expect(section()).toBeUndefined();
  });

  it('stay when they cannot be taken away, and say why', async () => {
    await start([one('arm')], { 'DELETE /waiting/arm': fail(503, 'unavailable') });
    await click('Take away: arm.stl');
    const [, yes] = page.get('[role="dialog"]').findAll('button').filter((part) => part.text() !== '');
    await yes?.trigger('click');
    await flushPromises();
    expect(page.get('[role="dialog"]').text()).toContain('database');
    expect(lines()).toHaveLength(1);
  });

  it('are looked at again while the server reads them, and when the page is back', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    const { there, bodies, wrapper } = await start([one('plate', { name: 'plate.gcode', picture: null, analysis: 'pending' })]);
    expect(line('plate.gcode').find('img').exists()).toBe(false);
    there[0] = one('plate', { name: 'plate.gcode', picture: null, plate: 2, analysis: 'done' });
    await vi.advanceTimersByTimeAsync(1500);
    expect(line('plate.gcode').get('img').attributes('src')).toBe('/api/v1/waiting/plate/picture?plate=2');
    const asked = bodies('GET /waiting').length;
    await vi.advanceTimersByTimeAsync(60_000);
    expect(bodies('GET /waiting')).toHaveLength(asked);
    document.dispatchEvent(new Event('visibilitychange'));
    await flushPromises();
    expect(bodies('GET /waiting')).toHaveLength(asked + 1);
    wrapper.unmount();
    document.dispatchEvent(new Event('visibilitychange'));
    expect(bodies('GET /waiting')).toHaveLength(asked + 1);
    vi.useRealTimers();
  });

  it('are not shown to those who can only look', async () => {
    const { bodies } = await start([one('arm')], {}, { role: 'viewer' });
    expect([section(), button('Add files'), page.find('input[type="file"]').exists()]).toEqual([undefined, undefined, false]);
    expect(bodies('GET /waiting')).toEqual([]);
  });
});

describe('the picture of a file that waits', () => {
  const SHAPE = { x: 72, y: 44, z: 64, volume: 39_900 };
  beforeEach(() => {
    vi.mocked(Stage).mockImplementation(function () {
      return {
        set: vi.fn(), setLook: vi.fn(), resize: vi.fn(), dispose: vi.fn(), turn: vi.fn(), setFree: vi.fn(), reset: vi.fn(),
        snapshot: vi.fn(async () => ({ image: 'drawn' as unknown as Blob, scale: 0.25 })),
      } as unknown as Stage;
    });
    vi.mocked(load).mockReset();
    vi.mocked(load).mockResolvedValue({ positions: new Float32Array(9), normals: new Int16Array(12), shape: SHAPE });
  });

  it('is drawn out of sight, one after the other', async () => {
    const naked = { picture: null };
    const { bodies } = await start([one('b', naked), one('a', naked)], {
      'PUT /waiting/a/picture': one('a'), 'PUT /waiting/b/picture': one('b'),
    });
    await vi.waitFor(() => expect(section()?.findAll('li img')).toHaveLength(2), PATIENCE);
    expect(vi.mocked(load).mock.calls.map(([{ url }]) => url)).toEqual([
      '/api/v1/waiting/b/content', '/api/v1/waiting/a/content',
    ]);
    expect(bodies('PUT /waiting/a/picture')).toHaveLength(1);
    await vi.waitFor(() => expect(section()?.find('.easel').exists()).toBe(false), PATIENCE);
  });

  it('is finished before the one of a file that came meanwhile', async () => {
    let read: () => void = () => undefined;
    const object = { positions: new Float32Array(9), normals: new Int16Array(12), shape: SHAPE };
    vi.mocked(load).mockImplementationOnce(() => new Promise((resolve) => (read = () => resolve(object))));
    const { there, bodies } = await start([one('a', { picture: null })], {
      'PUT /waiting/a/picture': one('a'), 'PUT /waiting/b/picture': one('b'),
    });
    await vi.waitFor(() => expect(load).toHaveBeenCalledTimes(1), PATIENCE);
    // The newest one comes first in the list.
    there.unshift(one('b', { picture: null }));
    await useWaiting().load();
    await flushPromises();
    expect(load).toHaveBeenCalledTimes(1);
    read();
    await vi.waitFor(() => expect(section()?.findAll('li img')).toHaveLength(2), PATIENCE);
    expect(bodies('PUT /waiting/a/picture')).toHaveLength(1);
  });

  it('is left for later when it took the page away the time before', async () => {
    localStorage.setItem('slicebook.drawing', 'b');
    const { wrapper, bodies } = await start([one('b', { picture: null }), one('a', { picture: null })], { 'PUT /waiting/a/picture': one('a') });
    await vi.waitFor(() => expect(bodies('PUT /waiting/a/picture')).toHaveLength(1), PATIENCE);
    await vi.waitFor(() => expect(section()?.find('.easel').exists()).toBe(false), PATIENCE);
    expect(vi.mocked(load).mock.calls.map(([{ url }]) => url)).toEqual(['/api/v1/waiting/a/content']);
    expect(localStorage.getItem('slicebook.drawing')).toBe('b');
    wrapper.unmount();
    localStorage.clear();
  });

  it('is missing without a word when it cannot be drawn', async () => {
    vi.mocked(load).mockRejectedValueOnce(new Error('broken'));
    await start([one('b', { picture: null }), one('a', { picture: null })], { 'PUT /waiting/a/picture': fail(422, 'wrong_content') });
    await vi.waitFor(() => expect(load).toHaveBeenCalledTimes(2), PATIENCE);
    await vi.waitFor(() => expect(section()?.find('.easel').exists()).toBe(false), PATIENCE);
    expect(section()?.find('[role="alert"]').exists()).toBe(false);
    expect(section()?.find('li img').exists()).toBe(false);
  });

  it('is left to the server for a sliced file, and to its project for a very large one', async () => {
    await start([
      one('plate', { name: 'plate.gcode.3mf', picture: null, plate: 1, analysis: 'done' }),
      one('read', { name: 'read.3mf', picture: null, analysis: 'pending' }),
      one('refused', { name: 'refused.3mf', picture: null, analysis: 'away' }),
      one('huge', { picture: null, size: 200_000_000 }),
      one('notes', { name: 'notes.pdf', picture: null }),
    ]);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(load).not.toHaveBeenCalled();
  });
});

describe('sending files without a project', () => {
  const UPLOAD = { id: 'u1', size: 5, received: 0 };
  const routes = { 'POST /waiting/uploads': UPLOAD, 'PUT /waiting/uploads/u1': { ...UPLOAD, received: 5 } };
  /** Give files to a file input, which scripts cannot do in a browser. */
  const pick = async (...files: File[]) => {
    const input = page.get('input[type="file"]');
    Object.defineProperty(input.element, 'files', { value: files, configurable: true });
    await input.trigger('change');
    await flushPromises();
  };
  const settled = () => vi.waitFor(() => expect(useWaiting().sending).toBe(0), PATIENCE);

  it('starts with a button, or with files dropped anywhere', async () => {
    const { bodies, there } = await start([], {
      ...routes, 'POST /waiting': (body: unknown) => (there.unshift(one((body as { name: string }).name.slice(0, -4))), there[0]),
    });
    await pick(file('arm.stl'));
    await settled();
    const drop = Object.assign(new Event('drop', { cancelable: true }), { dataTransfer: { types: ['Files'], files: [file('hook.stl')] } });
    window.dispatchEvent(drop);
    await flushPromises();
    await settled();
    expect(bodies('POST /waiting')).toEqual([{ upload_id: 'u1', name: 'arm.stl' }, { upload_id: 'u1', name: 'hook.stl' }]);
    await flushPromises();
    expect(lines().map((part) => part.get('strong').text()).sort()).toEqual(['arm.stl', 'hook.stl']);
  });

  it('says how many are left, and stops when asked', async () => {
    let arrive: (state: object) => void = () => undefined;
    const slow = new Promise<object>((resolve) => (arrive = resolve));
    const { requests } = await start([], {
      ...routes, 'PUT /waiting/uploads/u1': () => slow, 'DELETE /waiting/uploads/u1': undefined, 'POST /waiting': one('arm'),
    });
    await pick(file('arm.stl'), file('hook.stl'));
    await vi.waitFor(() => expect(requests.some(({ route }) => route.startsWith('PUT'))).toBe(true), PATIENCE);
    expect(section()?.get('[role="status"]').text()).toBe('Sending 2 files');
    // More of them join the queue.
    await pick(file('lid.stl'));
    expect(section()?.get('[role="status"]').text()).toBe('Sending 3 files');
    // The browser asks before the page is closed.
    expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(false);
    await click('Stop sending');
    arrive({ ...UPLOAD, received: 5 });
    await settled();
    await flushPromises();
    expect(section()).toBeUndefined();
    expect(requests.some(({ route }) => route === 'POST /waiting')).toBe(false);
    expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(true);
  });

  it('goes on after one that fails, and sends it again when that can help', async () => {
    let full = true;
    const { bodies } = await start([], {
      ...routes,
      'POST /waiting': (body: unknown) => {
        const { name } = body as { name: string };
        if (name === 'fake.stl') return fail(422, 'wrong_content');
        return full ? fail(507, 'disk_full') : one('arm');
      },
    });
    await pick(file('fake.stl'), file('arm.stl'));
    await settled();
    const alerts = () => section()?.findAll('[role="alert"]').map((part) => part.text()) ?? [];
    expect(alerts()).toHaveLength(2);
    expect(alerts()[0]).toContain('fake.stl did not arrive. The content does not match the extension');
    full = false;
    await click('Try again');
    await settled();
    // What is wrong with the other one is still wrong.
    expect(bodies('POST /waiting').map((body) => (body as { name: string }).name)).toEqual(['fake.stl', 'arm.stl', 'arm.stl']);
    expect(alerts()).toEqual([]);
  });

  it('offers nothing again for a file that is refused for good, and forgets it once it was read', async () => {
    const { wrapper } = await start([], { ...routes, 'POST /waiting': fail(422, 'wrong_content') });
    await pick(file('fake.stl'));
    await settled();
    expect(button('Try again')).toBeUndefined();
    expect(useWaiting().lost).toHaveLength(1);
    wrapper.unmount();
    expect(useWaiting().lost).toEqual([]);
  });

  it('forgets everything when someone else signs in', async () => {
    await start([one('arm')]);
    const waiting = useWaiting();
    expect(waiting.files).toHaveLength(1);
    useSession().apply(signedIn({ id: 'other' }));
    expect(waiting.files).toEqual([]);
  });
});

describe('files that a phone shares', () => {
  /** What the script of the browser answers, or nothing. */
  function install(files?: File[]) {
    const postMessage = vi.fn((_: unknown, [port]: MessagePort[]) => files && port?.postMessage(files));
    vi.stubGlobal('navigator', Object.create(navigator, {
      serviceWorker: { value: { ready: Promise.resolve({ active: { postMessage } }) } },
    }) as Navigator);
    return () => postMessage.mock.calls.map(([asked]) => asked);
  }
  const shown = (standalone: boolean) =>
    vi.spyOn(window, 'matchMedia').mockImplementation((query) => ({
      matches: standalone && query.includes('standalone'), addEventListener() {}, removeEventListener() {},
    }) as unknown as MediaQueryList);
  beforeEach(() => window.history.replaceState(null, '', '/?shared=k1'));
  afterEach(() => {
    window.history.replaceState(null, '', '/');
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('are given once, to the page that has their key', async () => {
    const asked = install(['arm.stl' as unknown as File]);
    shown(true);
    watchShared();
    expect(await takeShared()).toEqual(['arm.stl']);
    expect(await takeShared()).toBeUndefined();
    expect(asked()).toEqual([{ shared: 'k1' }]);
  });

  it('do not stay where another page could find them, when they are not taken', async () => {
    const asked = install(['unasked.stl' as unknown as File]);
    shown(false);
    watchShared();
    await vi.waitFor(() => expect(asked()).toEqual([{ shared: 'k1' }]));
    expect(await takeShared()).toBeUndefined();
  });

  it('are known to be lost when the script was stopped', async () => {
    vi.useFakeTimers();
    install();
    shown(true);
    watchShared();
    const files = takeShared();
    await vi.advanceTimersByTimeAsync(5000);
    expect(await files).toEqual([]);
  });

  it.each([
    ['outside the installed application, where any site could send some', '/?shared=k1', false, true],
    ['when nothing was shared', '/', true, true],
    ['by a browser that has no script', '/?shared', true, false],
  ])('are not taken %s', async (_, address, standalone, script) => {
    window.history.replaceState(null, '', address);
    if (script) install(['arm.stl' as unknown as File]);
    shown(standalone);
    watchShared();
    expect(await takeShared()).toBeUndefined();
  });

  it('are sent as soon as the home page is there', async () => {
    install([file('arm.stl')]);
    // The channel of the pretend browser copies what goes through it.
    const channel = () => {
      const port1: { onmessage?: (event: object) => void } = {};
      return { port1, port2: { postMessage: (data: unknown) => port1.onmessage?.({ data }) } };
    };
    vi.stubGlobal('MessageChannel', function () { return channel(); });
    shown(true);
    watchShared();
    const state = { id: 'u1', size: 5, received: 5 };
    const { bodies } = await start([], { 'POST /waiting/uploads': state, 'POST /waiting': one('arm') });
    await vi.waitFor(() => expect(bodies('POST /waiting')).toEqual([{ upload_id: 'u1', name: 'arm.stl' }]), PATIENCE);
  });

  it('are asked for again when they got lost', async () => {
    install([]);
    shown(true);
    watchShared();
    await start([]);
    await vi.waitFor(() => expect(page.text()).toContain('Share it once more'), PATIENCE);
  });
});
