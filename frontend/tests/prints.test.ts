import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { Print, Project } from '@/api/client';
import { redraw } from '@/photo';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import HomeView from '@/views/HomeView.vue';
import PrintsView from '@/views/PrintsView.vue';
import ProjectView from '@/views/project/ProjectView.vue';
import ServerPage from '@/views/settings/ServerPage.vue';

import { agree, fail, open, serve, signedIn } from './server';

vi.mock('@/three/read', () => ({ formatOf: () => undefined }));
vi.mock('@/photo', () => ({ redraw: vi.fn() }));

const page = new DOMWrapper(document.body);
const PATIENCE = { timeout: 4000 };
const dialog = () => page.get('[role="dialog"]');

const PRINT: Print = {
  id: 'pr1', printed_at: '2026-12-20T17:30:00Z', result: 'failed', cause: 'adhesion',
  version: { file_id: 'plate', number: 1 }, file_name: 'plate.gcode.3mf', number: 1, plate: null,
  printer: 'Snapmaker U1', seconds: 9360, grams: 41.2, notes: 'A corner lifted.', author: 'owner',
  photos: ['ph1'], spools: [], cost: null,
};
const plate = (number: number, seconds: number, grams: number) => ({
  number, name: '', seconds, grams, layers: null, filaments: [], objects: [], picture: false,
});
const PROJECT: Project = {
  id: 'p1', title: 'Camera mount', description: '', status: 'active', role: 'owner', tags: [],
  cover: null, folder: 'camera-mount', created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z',
  notes: [], links: [], prints: [PRINT],
  photos: [{ id: 'ph1', caption: '', width: 8, height: 6, print_id: 'pr1' }],
  members: [{ user_id: 'owner-id', username: 'owner', role: 'owner' }],
  files: [
    {
      id: 'plate', name: 'plate.gcode.3mf', role: 'sliced', color: null, cleaned: true,
      versions: [
        {
          number: 1, size: 1000, sha256: 'x', comment: '', sent_as: null, created_at: '2026-12-21T18:00:00Z',
          author: 'owner', analysis: 'done', shape: null, picture: null, light: [], cost: null, side: 0, sources: [],
          details: {
            slicer: 'OrcaSlicer', printer: 'Bambu Lab A1 mini', nozzle: 0.4, layer_height: 0.2,
            plates: [plate(1, 9360, 41.2), plate(2, 1800, 5)], personal: [], variants: [],
          },
        },
      ],
    },
  ],
};

async function click(text: string): Promise<void> {
  const button = page
    .findAll('button')
    .find((one) => (one.attributes('aria-label') ?? one.text()) === text);
  if (!button) throw new Error(`no button "${text}"`);
  await button.trigger('click');
  await flushPromises();
}
const field = (label: string) => {
  const found = dialog().findAll('label').find((one) => one.text() === label);
  return dialog().get<HTMLInputElement>(`#${found?.attributes('for')}`);
};
const submit = async () => {
  await dialog().get('form').trigger('submit');
  await flushPromises();
};

beforeEach(() => {
  setActivePinia(createPinia());
  useSession().apply(signedIn());
  // The pretend browser does not show files.
  URL.createObjectURL = vi.fn(() => 'blob:photo');
  URL.revokeObjectURL = vi.fn();
});

async function openProject(routes = {}, address = '/projects/p1') {
  const requests = serve({
    'GET /projects/p1': PROJECT,
    'GET /prints': [{ project_id: 'p2', project: 'Vase', print: { ...PRINT, printer: 'Prusa MK4S' } }],
    ...routes,
  });
  await router.push(address);
  const wrapper = await open(ProjectView, {}, 'unused');
  return { wrapper, requests };
}

describe('writing a print down', () => {
  it('only asks how it went: the file says the rest', async () => {
    const { requests } = await openProject({ 'POST /projects/p1/prints': PRINT });
    await click('Write a print down');
    expect(dialog().text()).toContain('plate.gcode.3mf, v1, Bambu Lab A1 mini, 2 h 36 min, 41 g');
    await submit();
    const sent = requests.find(({ route }) => route === 'POST /projects/p1/prints')?.body;
    expect(sent).toMatchObject({
      result: 'success', cause: null, plate: 1, printer: 'Bambu Lab A1 mini', seconds: 9360,
      grams: 41.2, version: { file_id: 'plate', number: 1 },
    });
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(useSession().journal).toBe('used');
  });

  it('shows the spools and the cost of a print', async () => {
    const spool = { id: '1', source: 'Spoolman', name: 'Prusament Orange', material: 'PETG', color: '#f0b010', grams: 41.2 };
    const print: Print = {
      ...PRINT, cost: { total: 1.3, currency: 'EUR', parts: { filament: 1.3 }, basis: {}, sale: null, filaments: [] },
      spools: [{ ...spool, told: 'yes' }, { ...spool, id: '2', name: 'Galaxy', told: 'unsure' }],
    };
    const { wrapper } = await openProject({ 'GET /projects/p1': { ...PROJECT, prints: [print] } });
    expect(wrapper.text()).toContain('41 g, cost \u20ac1.30');
    expect(wrapper.text()).toContain('Galaxy, 41 g, to check in Spoolman');
  });

  it('takes another plate, a cause and a photo', async () => {
    vi.mocked(redraw).mockResolvedValue({ size: 5, slice: () => 'drawn' } as unknown as Blob);
    const { requests } = await openProject({
      'POST /projects/p1/prints': PRINT,
      'POST /projects/p1/uploads': { id: 'u1', size: 5, received: 0 },
      'PUT /projects/p1/uploads/u1': { id: 'u1', size: 5, received: 5 },
      'POST /projects/p1/photos': PROJECT.photos[0],
    });
    await click('Write a print down');
    await dialog().get('input[value="failed"]').setValue();
    await field('Cause').setValue('clog');
    await field('Plate').setValue('2');
    expect([field('Hours'), field('Minutes'), field('Filament (g)')].map(({ element }) => element.value)).toEqual(['0', '30', '5']);
    expect(dialog().findAll('datalist option').map((one) => one.attributes('value'))).toEqual(['Snapmaker U1', 'Prusa MK4S']);
    const input = dialog().get('input[type="file"]');
    Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'IMG.jpg')] });
    await input.trigger('change');
    await flushPromises();
    expect(dialog().find('.photos img').exists()).toBe(true);
    await submit();
    const body = (route: string) => requests.find((one) => one.route === route)?.body;
    await vi.waitFor(() => expect(body('POST /projects/p1/photos')).toEqual({ upload_id: 'u1', caption: '', print_id: 'pr1' }), PATIENCE);
    expect(body('POST /projects/p1/prints')).toMatchObject({ result: 'failed', cause: 'clog', plate: 2, seconds: 1800 });
  });

  it('starts straight from the home page', async () => {
    await openProject({}, '/projects/p1?file=plate&print=new');
    await vi.waitFor(() => expect(dialog().text()).toContain('Write a print down'), PATIENCE);
    await vi.waitFor(() => expect(router.currentRoute.value.query.print).toBeUndefined(), PATIENCE);
  });

  it('does not write twice when only a photo failed', async () => {
    vi.mocked(redraw).mockResolvedValue({ size: 5, slice: () => 'drawn' } as unknown as Blob);
    const { requests } = await openProject({
      'POST /projects/p1/prints': PRINT,
      'PUT /projects/p1/prints/pr1': PRINT,
      'POST /projects/p1/uploads': fail(507, 'disk_full'),
    });
    await click('Write a print down');
    const input = dialog().get('input[type="file"]');
    Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'IMG.jpg')] });
    await input.trigger('change');
    await flushPromises();
    await submit();
    expect(dialog().text()).toContain('not enough room');
    await submit();
    const routes = requests.map(({ route }) => route).filter((route) => route.includes('/prints'));
    expect(routes.slice(-2)).toEqual(['POST /projects/p1/prints', 'PUT /projects/p1/prints/pr1']);
  });
});

describe('prints of a project', () => {
  it('are listed, corrected and deleted', async () => {
    const { wrapper, requests } = await openProject({
      'PUT /projects/p1/prints/pr1': PRINT,
      'DELETE /projects/p1/prints/pr1': undefined,
    });
    for (const text of ['Failed', 'Came off the plate', 'Snapmaker U1, 2 h 36 min, 41 g', 'A corner lifted.']) {
      expect(wrapper.text()).toContain(text);
    }
    // Its photo is with it, not among those of the project.
    expect(wrapper.text()).toContain('No photo.');
    const change = 'Change: plate.gcode.3mf, v1, Dec 20, 2026';
    await click(change);
    expect(field('Printer').element.value).toBe('Snapmaker U1');
    await field('Remarks').setValue('Too cold.');
    await submit();
    expect(requests.find(({ route }) => route.startsWith('PUT'))?.body).toMatchObject({ notes: 'Too cold.' });
    await click(change);
    await agree(requests, () => click('Delete'), 'Delete the print of Dec 20, 2026?', 'Delete');
    expect(requests.map(({ route }) => route)).toContain('DELETE /projects/p1/prints/pr1');
  });

  it('keep the name of a version that is gone', async () => {
    const lost = { ...PRINT, version: null };
    const { requests } = await openProject({
      'GET /projects/p1': { ...PROJECT, prints: [lost] },
      'PUT /projects/p1/prints/pr1': lost,
    });
    await click('Change: plate.gcode.3mf, v1, Dec 20, 2026');
    expect(field('File').findAll('option')[0]?.text()).toBe('plate.gcode.3mf, v1');
    await submit();
    expect(requests.find(({ route }) => route.startsWith('PUT'))?.body).not.toHaveProperty('version.number');
  });

  it('are nowhere when the journal is off', async () => {
    serve({ 'GET /projects/p1': { ...PROJECT, prints: [] } });
    await router.push('/projects/p1');
    const wrapper = await open(ProjectView, {}, 'off');
    expect(wrapper.text()).not.toContain('Write a print down');
  });
});

it('the journal lists every project, page by page', async () => {
  const many = Array.from({ length: 50 }, (_, i) => ({
    project_id: 'p1', project: 'Lamp', print: { ...PRINT, id: `pr${i}` },
  }));
  const fetch = vi.fn();
  serve({ 'GET /prints': () => (fetch(), many) });
  const wrapper = await open(PrintsView, {}, 'used');
  expect(wrapper.findAll('li')).toHaveLength(50);
  await click('Show older entries');
  await wrapper.get('select').setValue('failed');
  await flushPromises();
  expect(fetch).toHaveBeenCalledTimes(3);
});

describe('home', () => {
  const summary = (title: string, status: string) => ({
    id: title, title, status, role: 'owner', updated_at: '2026-12-21T18:00:00Z', files: 1,
    version: 1, cover: null, object: null,
  });
  const recent = (role: string) => ({
    project_id: 'Lamp', project: 'Lamp', file_id: role, name: `${role}.x`, role, number: 2,
    sent_as: null,
  comment: '', created_at: '2026-12-21T18:00:00Z', object: null, cost: null,
  });
  const routes = {
    'GET /projects': [summary('Lamp', 'active'), summary('Vase', 'done')],
    'GET /recent-files': [{ ...recent('sliced'), cost: { total: 0.89, currency: 'EUR', parts: {}, basis: {}, sale: null } }, recent('mesh')],
    'GET /prints': [{ project_id: 'Lamp', project: 'Lamp', print: PRINT }],
  };

  it('shows where work goes on', async () => {
    serve(routes);
    const push = vi.spyOn(router, 'push').mockResolvedValue(undefined);
    const wrapper = await open(HomeView, {}, 'used');
    expect(wrapper.text()).toContain('Lampv1, in progress');
    expect(wrapper.text()).not.toContain('Vase');
    expect(wrapper.text()).toContain('mesh.x, v2');
    expect(wrapper.findAll('.aside .text .muted').slice(0, 2).map((one) => one.text())).toEqual(['Lamp, Dec 21, 2026, cost €0.89', 'Lamp, Dec 21, 2026']);
    expect(wrapper.text()).toContain('Last prints');
    await click('Write down: sliced.x');
    expect(push).toHaveBeenCalledWith({ path: '/projects/Lamp', query: { file: 'sliced', print: 'new' } });
  });

  it('does not mention prints to those who have none', async () => {
    const requests = serve(routes);
    const wrapper = await open(HomeView, {}, 'off');
    expect(wrapper.text()).not.toContain('Last prints');
    expect(wrapper.findAll('button').map((one) => one.text())).toEqual(['New project']);
    expect(requests.map(({ route }) => route)).not.toContain('GET /prints');
  });

  it('helps to start', async () => {
    serve({ 'GET /projects': [], 'GET /recent-files': [] });
    expect((await open(HomeView)).text()).toContain('No project yet');
  });
});

it('the journal is switched off in the settings', async () => {
  let settings = { trusted_proxies: [], audit_days: 90, trash_days: 30, print_journal: true, max_upload_mb: 500 };
  const requests = serve({
    'GET /settings': () => ({ settings, seen_address: null }),
    'GET /updates': { enabled: null, checked_at: null, problem: null, installed: '1.0.0', available: null, page: null, releases: [], notes: [] },
    'PUT /settings': (body: unknown) => (settings = body as typeof settings),
    'GET /session': { ...signedIn(), journal: 'off' },
  });
  const wrapper = await open(ServerPage, {}, 'used');
  await wrapper.findAll('button[role="switch"]').at(-1)?.trigger('click');
  await flushPromises();
  expect(requests.find(({ route }) => route === 'PUT /settings')?.body).toMatchObject({ print_journal: false });
  expect(useSession().journal).toBe('off');
});
