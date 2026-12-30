import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { ProjectSummary, UndrawnFile } from '@/api/client';
import { load } from '@/three/reader';
import { Stage } from '@/three/stage';
import LibraryView from '@/views/LibraryView.vue';

import { fail, open, serve } from './server';

// What draws needs a graphics card: the end-to-end tests cover it.
vi.mock('@/three/reader', () => ({ load: vi.fn(), compare: vi.fn(), prepare: vi.fn() }));
vi.mock('@/three/stage', () => ({ Stage: vi.fn() }));

const page = new DOMWrapper(document.body);
const PATIENCE = { timeout: 4000 };
const SHAPE = { x: 72, y: 44, z: 64, volume: 39_900 };
const OBJECT = { positions: new Float32Array(9), normals: new Int16Array(12), shape: SHAPE };
const project = {
  id: 'p1', title: 'Lamp', description: '', status: 'active', role: 'owner', tags: [], files: 1, cover: null, prints: 0,
  created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z',
} as unknown as ProjectSummary;
const undrawn = (id: string, more: Partial<UndrawnFile> = {}): UndrawnFile => ({
  project_id: 'p1', project: 'Lamp', file_id: id, name: `${id}.stl`, number: 1, size: 1000, color: null, side: 0,
  plate: null, light: false, ...more,
});
const pathOf = (id: string, what: string) => `PUT /projects/p1/files/${id}/versions/1/${what}`;

const snapshot = vi.fn();
let requests: ReturnType<typeof serve>;
const sent = (route: string) => requests.filter((one) => one.route === route).length;

/** The page of the projects, while the server knows files without a picture. */
async function start(files: UndrawnFile[], routes: Record<string, unknown> = {}, account = {}) {
  const there = [...files];
  const drawn = (id: string) => () => {
    there.splice(there.findIndex(({ file_id }) => file_id === id), 1);
    return {};
  };
  requests = serve({
    'GET /projects': [project], 'GET /undrawn-files': () => [...there],
    ...Object.fromEntries(files.map(({ file_id }) => [pathOf(file_id, 'picture'), drawn(file_id)])),
    ...routes,
  });
  const wrapper = await open(LibraryView, account);
  await flushPromises();
  return { wrapper, there };
}
const button = (text: string) => page.findAll('button').find((one) => one.text() === text);
async function click(text: string): Promise<void> {
  const found = button(text);
  if (!found) throw new Error(`no button "${text}"`);
  await found.trigger('click');
  await flushPromises();
}
/** What the menu of the page holds. A number stands at the end of its line. */
async function menu(): Promise<string[]> {
  await openMenu();
  const items = page.findAll('[role="menuitem"]').map((one) => one.text());
  await page.get('[role="menu"]').trigger('keydown', { key: 'Escape' });
  await flushPromises();
  return items;
}
async function openMenu(): Promise<void> {
  // A test may open the page twice.
  await page.findAll('[aria-label="Actions on projects"]').at(-1)?.trigger('keydown', { key: 'Enter' });
  await flushPromises();
}
async function draw(): Promise<void> {
  await openMenu();
  await page.findAll('[role="menuitem"]').find((one) => one.text().startsWith('Draw'))?.trigger('click');
  await flushPromises();
}

beforeEach(() => {
  localStorage.clear();
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({} as never);
  snapshot.mockReset();
  snapshot.mockResolvedValue({ image: 'drawn', scale: 0.25 });
  vi.mocked(Stage).mockImplementation(function () {
    return {
      set: vi.fn(), setLook: vi.fn(), resize: vi.fn(), dispose: vi.fn(), turn: vi.fn(), setFree: vi.fn(), reset: vi.fn(),
      snapshot,
    } as unknown as Stage;
  });
  vi.mocked(load).mockReset();
  vi.mocked(load).mockResolvedValue(OBJECT);
});

describe('the pictures that are missing', () => {
  it('are not talked about when there are none, nor to those who cannot send one', async () => {
    await start([]);
    expect(await menu()).toEqual(['Import folders', 'Trash']);
    await start([undrawn('arm')], {}, { role: 'viewer' });
    expect(sent('GET /undrawn-files')).toBe(0);
    vi.mocked(HTMLCanvasElement.prototype.getContext).mockReturnValue(null);
    // A browser without three dimensions has nothing to offer.
    await start([undrawn('arm')]);
    expect(await menu()).toEqual(['Import folders', 'Trash']);
  });

  it('are all drawn after a click, one at a time', async () => {
    const { wrapper } = await start([
      undrawn('arm', { side: 2, color: '#ff0000' }),
      undrawn('plates', { name: 'plates.3mf', plate: 1, light: true }),
    ]);
    expect(await menu()).toEqual(['Import folders', 'Draw the missing pictures2', 'Trash']);
    expect(load).not.toHaveBeenCalled();
    await draw();
    await vi.waitFor(() => expect(wrapper.text()).toContain('2 pictures were drawn.'), PATIENCE);
    const base = '/api/v1/projects/p1/files';
    expect(vi.mocked(load).mock.calls.map(([source]) => source)).toEqual([
      { url: `${base}/arm/versions/1/content`, format: 'stl', plate: undefined, light: undefined, side: 2 },
      {
        url: `${base}/plates/versions/1/content`, format: '3mf', plate: 1, side: 0,
        light: `${base}/plates/versions/1/light?plate=1`,
      },
    ]);
    expect([sent(pathOf('arm', 'picture')), sent(pathOf('plates', 'picture'))]).toEqual([1, 1]);
    // The projects around have them too, and nothing is left on the page.
    expect(sent('GET /projects')).toBeGreaterThan(1);
    expect(wrapper.find('.easel').exists()).toBe(false);
    expect(await menu()).toEqual(['Import folders', 'Trash']);
  });

  it('come with the light copy of a large object', async () => {
    vi.mocked(load).mockResolvedValue({ ...OBJECT, light: new Uint8Array(8) });
    const { wrapper } = await start([undrawn('arm')], { [pathOf('arm', 'light')]: {} });
    await draw();
    await vi.waitFor(() => expect(wrapper.text()).toContain('One picture was drawn.'), PATIENCE);
    expect(sent(pathOf('arm', 'light'))).toBe(1);
  });

  it('can wait: what is drawn stays drawn', async () => {
    let read: () => void = () => undefined;
    vi.mocked(load)
      .mockResolvedValueOnce(OBJECT)
      .mockImplementationOnce(() => new Promise((resolve) => (read = () => resolve(OBJECT))));
    const { wrapper } = await start([undrawn('arm'), undrawn('base'), undrawn('cover')]);
    await draw();
    await vi.waitFor(() => expect(wrapper.text()).toContain('Drawing base.stl'), PATIENCE);
    expect(wrapper.text()).toContain('2 of 3');
    expect(wrapper.get('[role="progressbar"]').attributes('aria-valuenow')).toBe('33');
    await click('Stop');
    read();
    await flushPromises();
    expect(wrapper.text()).toContain('One picture was drawn.');
    expect(await menu()).toContain('Draw the missing pictures2');
    expect(sent(pathOf('base', 'picture'))).toBe(0);
  });

  it('are given up without a word when the page is left while one is drawn', async () => {
    let failed: (problem: Error) => void = () => undefined;
    snapshot.mockImplementationOnce(() => new Promise((_resolve, reject) => (failed = reject)));
    const { wrapper } = await start([undrawn('arm')]);
    await draw();
    await vi.waitFor(() => expect(snapshot).toHaveBeenCalled(), PATIENCE);
    await click('Stop');
    failed(new Error('nothing to draw on'));
    await flushPromises();
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
    expect(sent(pathOf('arm', 'picture'))).toBe(0);
  });

  it('say which files are damaged, once', async () => {
    vi.mocked(load).mockRejectedValueOnce(new Error('nothing to show'));
    const { wrapper } = await start([undrawn('arm'), undrawn('base')]);
    await draw();
    await vi.waitFor(() => expect(wrapper.text()).toContain('One picture was drawn.'), PATIENCE);
    expect(wrapper.text()).toContain('This file cannot be drawn.');
    const link = wrapper.findAll('a').find((one) => one.text() === 'arm.stl');
    expect(link?.attributes('href')).toBe('/projects/p1?file=arm');
    // The next visit does not offer it again.
    await start([undrawn('arm')]);
    expect(await menu()).toEqual(['Import folders', 'Trash']);
    // A new version may be better.
    await start([undrawn('arm', { number: 2 })]);
    expect(await menu()).toContain('Draw the missing pictures1');
  });

  it('do not come back to the one that took the page away', async () => {
    // As it is after the browser ran out of memory, or while another tab draws it.
    localStorage.setItem('slicebook.drawing', 'arm 1');
    const { wrapper } = await start([undrawn('arm'), undrawn('base')]);
    await draw();
    await vi.waitFor(() => expect(wrapper.text()).toContain('One picture was drawn.'), PATIENCE);
    expect(sent(pathOf('arm', 'picture'))).toBe(0);
    expect(localStorage.getItem('slicebook.drawing')).toBe('arm 1');
  });

  it('are written down while they are drawn, and until the page is left', async () => {
    vi.mocked(load).mockReturnValue(new Promise(() => undefined));
    const noted = () => localStorage.getItem('slicebook.drawing');
    const { wrapper } = await start([undrawn('arm')]);
    expect(noted()).toBe(null);
    await draw();
    expect(noted()).toBe('arm 1');
    window.dispatchEvent(new Event('pagehide'));
    expect(noted()).toBe(null);
    wrapper.unmount();
  });

  it('stop when the server cannot be reached, and accuse no file', async () => {
    vi.mocked(load).mockRejectedValue(new Error('answer 502'));
    let calls = 0;
    const { wrapper } = await start([undrawn('arm'), undrawn('base')], {
      'GET /undrawn-files': () => ((calls += 1) > 1 ? fail(401, 'signed_out') : [undrawn('arm'), undrawn('base')]),
    });
    await draw();
    await vi.waitFor(() => expect(wrapper.find('[role="alert"]').exists()).toBe(true), PATIENCE);
    expect(load).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).not.toContain('cannot be drawn');
    expect(localStorage.getItem('slicebook.undrawable')).toBeNull();
  });

  it('stop when one cannot be kept, and go on after a file that was deleted', async () => {
    const { wrapper } = await start([undrawn('arm'), undrawn('base'), undrawn('cover')], {
      [pathOf('arm', 'picture')]: fail(404, 'not_found'),
      [pathOf('base', 'picture')]: fail(507, 'disk_full'),
    });
    await draw();
    await vi.waitFor(() => expect(wrapper.find('[role="alert"]').exists()).toBe(true), PATIENCE);
    expect(sent(pathOf('base', 'picture'))).toBe(1);
    expect(sent(pathOf('cover', 'picture'))).toBe(0);
    expect(wrapper.text()).not.toContain('drawn.');
  });

  it('do not take the largest files on a phone, unless they have a light copy', async () => {
    vi.spyOn(window, 'matchMedia').mockImplementation(
      (query) => ({ matches: query === '(pointer: coarse)', addEventListener: vi.fn(), removeEventListener: vi.fn() }) as never,
    );
    await start([
      undrawn('huge', { size: 200_000_000 }), undrawn('known', { size: 200_000_000, light: true }), undrawn('arm'),
    ]);
    expect(await menu()).toContain('Draw the missing pictures2');
  });
});
