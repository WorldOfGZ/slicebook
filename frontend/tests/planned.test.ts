import { DOMWrapper, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { PlannedInProject, Print, Project, ProjectFile, Spool, Version } from '@/api/client';
import AppNav from '@/components/AppNav.vue';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import PrintsView from '@/views/PrintsView.vue';
import { needed } from '@/views/project/again';
import { blank } from '@/views/project/filament';
import ProjectView from '@/views/project/ProjectView.vue';

import { EMPTY, fail, NOBODY, open, serve, signedIn, TAKEN } from './server';

vi.mock('@/three/read', () => ({ formatOf: () => undefined }));

const page = new DOMWrapper(document.body);
const PATIENCE = { timeout: 4000 };

const plate = (number: number, more = {}) => ({
  number, name: '', seconds: 7200, grams: 60, layers: 320, objects: [], picture: false, pieces: [],
  filaments: [{ type: 'PETG', color: '#f0b010', grams: 60, metres: 20 }], ...more,
});
const line = (id: string, more: Partial<PlannedInProject> = {}): PlannedInProject => ({
  id, project_id: 'p1', project: 'Camera mount', editable: true, version: { file_id: 'gcode', number: 2 }, plate: null, copies: 1,
  file_name: 'arm.gcode', good: null, object: null, takes: plate(1), last: null, ...more,
});
const spool = (id: string, more: Partial<Spool> = {}): Spool => ({
  id, number: id, name: 'Halden Yellow', brand: 'Halden', material: 'PETG', color: '#f0b010', look: null, left: 640, full: 1000, price_per_kg: null,
  location: 'Shelf 1', used_at: null, page: null, source: 'Spoolman', zero_price: false, ...more,
} as Spool);
const print = (more: Partial<Print> = {}): Print => ({
  id: 'a', printed_at: '2026-11-03T20:15:00Z', result: 'success', cause: null, version: { file_id: 'gcode', number: 2 }, file_name: 'arm.gcode', number: 2,
  plate: null, printer: 'Workshop printer', seconds: 3600, grams: 50, notes: '', author: 'owner', photos: [], cost: null, failed_pieces: [], lost: null, lost_cost: null,
  spools: [{ id: '1', source: 'Spoolman', name: 'Halden Yellow', material: 'PETG', color: '#f0b010', look: null, grams: 50 }], ...more,
});
const yellow = (grams: string, more = {}) => ({ ...blank(grams), material: 'PETG', color: '#f0b010', ...more });

/** The list, with the spools of an integration when they are given. */
async function list(lines: PlannedInProject[], { spools, routes = {} }: { spools?: unknown; routes?: Record<string, unknown> } = {}) {
  const requests = serve({ 'GET /planned': lines, 'GET /prints': [], ...(spools ? { 'GET /spools': spools } : {}), ...routes });
  await router.push('/prints');
  const wrapper = await open(PrintsView, {}, 'used');
  if (spools) useSession().features = ['filament_source'];
  await wrapper.setProps({ view: 'planned' });
  await flushPromises();
  return { wrapper, requests };
}
const texts = (wrapper: VueWrapper, selector: string) => wrapper.findAll(selector).map((one) => one.text());

beforeEach(async () => {
  setActivePinia(createPinia());
  await router.push('/');
});

describe('what several prints take', () => {
  it('may be too much for a spool that is enough for each of them', () => {
    const spools = [spool('1', { left: 100 }), spool('2', { left: 900 })];
    const row = yellow('60', { kept: { id: '1', name: 'Halden Yellow', source: 'Spoolman' } });
    const [once] = needed([{ rows: [row], times: 1 }], spools);
    expect([once?.spool?.id, once?.missing]).toEqual(['1', 0]);
    const [twice, ...none] = needed([{ rows: [row], times: 1 }, { rows: [row], times: 1 }], spools);
    expect(none).toEqual([]);
    expect([twice?.row.grams, twice?.spool?.id, twice?.missing, twice?.instead?.id]).toEqual(['120', '1', 20, '2']);
    expect(needed([{ rows: [row], times: 3 }], spools)[0]?.missing).toBe(80);
  });

  it('is told by material and colour without a spool', () => {
    const all = needed([{ rows: [yellow('60'), { ...blank('5'), material: 'PLA' }], times: 2 }, { rows: [yellow('1.5')], times: 1 }], []);
    expect(all.map(({ row }) => [row.material, row.grams])).toEqual([['PETG', '121.5'], ['PLA', '10']]);
    expect(needed([{ rows: [yellow('')], times: 2 }], [])[0]?.row.grams).toBe('');
  });
});

describe('the list of what is to be printed', () => {
  it('is the second view of the prints', async () => {
    const requests = serve({ 'GET /planned': [], 'GET /prints': [] });
    await router.push('/prints');
    const wrapper = await open(PrintsView, {}, 'used');
    expect(requests.map(({ route }) => route)).not.toContain('GET /planned');
    expect(texts(wrapper, 'header label')).toEqual(expect.arrayContaining(['Journal', 'To print']));
    await wrapper.get('input[value="planned"]').setValue();
    await flushPromises();
    expect(router.currentRoute.value.path).toBe('/prints/planned');
    await wrapper.setProps({ view: 'planned' });
    await flushPromises();
    expect(wrapper.text()).toContain('Nothing to print');
    expect(wrapper.find('select').exists()).toBe(false);
    await wrapper.get('input[value="journal"]').setValue();
    await flushPromises();
    expect(router.currentRoute.value.path).toBe('/prints');
  });

  it('is not there without a journal', async () => {
    serve({ 'GET /prints': [] });
    const wrapper = await open(PrintsView, {}, 'off');
    await wrapper.setProps({ view: 'planned' });
    await flushPromises();
    expect(wrapper.text()).not.toContain('To print');
  });

  it('says what each line takes, and all of them together', async () => {
    const { wrapper } = await list(
      [
        line('l1', { copies: 2, last: print() }),
        line('l2', { project: 'Desk lamp', project_id: 'p2', plate: 2, takes: plate(2, { name: 'Shade' }), good: 3, object: null }),
      ],
      { spools: [spool('1', { left: 130 }), spool('2', { left: 900, location: 'Shelf 2' })] },
    );
    const [first, second] = wrapper.findAll('.room > ul > li');
    // What the last good print really took comes before what the file says.
    expect(first?.text()).toContain('arm.gcode, v2');
    expect(first?.text()).toContain('1 h 00 min, 50 g each time');
    expect(first?.get('a').attributes('href')).toBe('/projects/p1?file=gcode&print=2');
    expect(second?.text()).toContain('arm.gcode, v2, Plate 2, Shade');
    expect(second?.text()).toContain('2 h 00 min, 60 g');
    expect(second?.text()).not.toContain('each time');
    expect(second?.text()).toContain('This is not the good version: that one is v3.');
    expect(second?.get('a').attributes('href')).toBe('/projects/p2?file=gcode&print=2.2');

    const whole = wrapper.get('.whole').text();
    expect(whole).toContain('3 prints, 4 h 00 min, 160 g');
    expect(whole).toContain('30 g is missing');
    expect(whole).toContain('Another one has enough: Halden Yellow, 900 g, Shelf 2.');
  });

  it('tells apart the filaments of one print', async () => {
    const filaments = [{ type: 'PLA', color: '#ffffff', grams: 40, metres: 1 }, { type: 'PLA', color: '#d03020', grams: 20, metres: 1 }];
    const { wrapper } = await list([line('l1', { takes: plate(1, { filaments }) })]);
    expect(texts(wrapper, '.room > ul .spool')).toEqual(['PLA, 40 g', 'PLA, 20 g']);
    expect(wrapper.findAll('.whole li')).toHaveLength(2);
    // Nobody knows what is left: no word about it.
    expect(wrapper.get('.whole').text()).not.toContain('No spool');
  });

  it('says what it cannot count', async () => {
    const { wrapper } = await list([line('l1'), line('l2', { file_name: 'base.stl', takes: null })], { spools: fail(502, 'integration_failed') });
    const whole = wrapper.get('.whole').text();
    expect(whole).toContain('2 prints, 2 h 00 min, 60 g');
    expect(whole).toContain('1 file is not sliced');
    expect(whole).toContain('The spools do not answer');
  });

  it('keeps the number that someone typed, and puts back one that means nothing', async () => {
    const { wrapper, requests } = await list([line('l1')], { routes: { 'PUT /projects/p1/planned/l1': undefined } });
    const field = wrapper.get<HTMLInputElement>('input[type="number"]');
    const type = async (value: string) => {
      field.element.value = value;
      await field.trigger('input');
      await field.trigger('change');
      await flushPromises();
    };
    const sent = () => requests.filter(({ route }) => route.startsWith('PUT')).map(({ body }) => body);
    await type('3');
    expect(sent()).toEqual([{ copies: 3 }]);
    expect(wrapper.get('.whole').text()).toContain('3 prints');
    for (const wrong of ['', '0', '-2', '3']) await type(wrong);
    expect(field.element.value).toBe('3');
    expect(sent()).toHaveLength(1);
    await type('400');
    expect([field.element.value, sent().at(-1)]).toEqual(['99', { copies: 99 }]);
  });

  it('says when a number was not kept', async () => {
    const { wrapper } = await list([line('l1', { copies: 2 })], { routes: { 'PUT /projects/p1/planned/l1': fail(403, 'forbidden') } });
    const field = wrapper.get<HTMLInputElement>('input[type="number"]');
    await field.setValue('5');
    await field.trigger('change');
    await flushPromises();
    expect(field.element.value).toBe('2');
    expect(wrapper.get('.whole').text()).toContain('2 prints');
    expect(wrapper.text()).toContain('not allowed to do this');
  });

  it('gets shorter, down to nothing', async () => {
    const { wrapper, requests } = await list([line('l1'), line('l2')], {
      routes: { 'DELETE /projects/p1/planned/l1': undefined, 'DELETE /projects/p1/planned/l2': undefined },
    });
    const take = async () => {
      await wrapper.findAll('button').find((one) => one.text() === 'Take off the list')?.trigger('click');
      await flushPromises();
    };
    expect(useSession().planned).toBe(true);
    await take();
    expect(wrapper.findAll('.room > ul > li')).toHaveLength(1);
    expect(useSession().planned).toBe(true);
    await take();
    expect(requests.at(-1)?.route).toBe('DELETE /projects/p1/planned/l2');
    expect(wrapper.text()).toContain('Nothing to print');
    expect(useSession().planned).toBe(false);
  });

  it('stays when it could not be shortened', async () => {
    const { wrapper } = await list([line('l1')], { routes: { 'DELETE /projects/p1/planned/l1': fail(404, 'not_found') } });
    await wrapper.findAll('button').find((one) => one.text() === 'Take off the list')?.trigger('click');
    await flushPromises();
    expect(wrapper.findAll('.room > ul > li')).toHaveLength(1);
  });

  it('is only read by those who may only look', async () => {
    const { wrapper } = await list([line('l1', { editable: false, copies: 3 })]);
    expect(wrapper.find('input[type="number"]').exists()).toBe(false);
    expect(wrapper.findAll('button')).toHaveLength(0);
    expect(wrapper.get('.room > ul').text()).toContain('3 times');
  });

  it('is asked for again when it did not come', async () => {
    let away = true;
    const { wrapper } = await list([], { routes: { 'GET /planned': () => (away ? fail(500, 'internal') : [line('l1')]) } });
    expect(wrapper.find('.room').exists()).toBe(false);
    away = false;
    await wrapper.findAll('button').find((one) => one.text() === 'Try again')?.trigger('click');
    await flushPromises();
    expect(wrapper.get('.room').text()).toContain('arm.gcode');
  });

  it('is in the menu as soon as something is on it', async () => {
    serve({ 'GET /updates': null });
    const wrapper = await open(AppNav, {}, 'unused');
    expect(wrapper.text()).not.toContain('Prints');
    useSession().apply({ ...signedIn(), journal: 'unused', planned: true });
    await flushPromises();
    expect(wrapper.text()).toContain('Prints');
    expect(wrapper.text()).not.toContain('Filament');
  });
});

const version = (number: number, more: Partial<Version> = {}): Version => ({
  number, size: 1000 * number, sha256: `hash-${number}`, sent_as: null, comment: '', created_at: `2026-12-1${number}T18:00:00Z`,
  author: 'owner', analysis: 'done', details: null, shape: null, picture: null, light: [], cost: null, side: 0, sources: [], ...more,
});
const details = (...plates: ReturnType<typeof plate>[]) => ({
  slicer: 'OrcaSlicer 2.5', printer: 'Workshop printer', nozzle: 0.4, layer_height: 0.2, plates, bed: [], personal: [], variants: [], photos: 0, slicing: null,
}) as unknown as Version['details'];
const file = (id: string, name: string, role: ProjectFile['role'], versions: Version[]): ProjectFile => ({
  id, name, role, color: null, cleaned: true, good: null, quantity: 1, yields: 1, versions,
});
const MESH = file('arm', 'arm.stl', 'mesh', [version(1)]);
const GCODE = file('gcode', 'arm.gcode', 'sliced', [version(1, { details: details(plate(1)) }), version(2, { details: details(plate(1)) })]);
const PLATES = file('lamp', 'lamp.3mf', 'source', [version(1, { details: details(plate(1), plate(2, { grams: 12, filaments: [{ type: 'PETG', color: '#f0b010', grams: 12, metres: 4 }] })) })]);
const project = (files: ProjectFile[], more: Partial<Project> = {}): Project => ({
  id: 'p1', title: 'Camera mount', description: '', status: 'active', role: 'owner', tags: [], cover: null, folder: 'camera-mount', ...NOBODY, size: TAKEN,
  created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z', files, notes: [], photos: [], links: [], hardware: [], complete: EMPTY, made: null,
  planned: [], prints: [], members: [{ user_id: 'owner-id', username: 'owner', role: 'owner' }], ...more,
});
async function show(of: Project, query = '', routes: Record<string, unknown> = {}) {
  const requests = serve({ 'GET /projects/p1': of, 'GET /prints': [], ...routes });
  await router.push(`/projects/p1${query}`);
  const wrapper = await open(ProjectView, {}, 'used');
  await flushPromises();
  return { wrapper, requests };
}
const dialog = () => page.get('[role="dialog"]');
const press = async (text: string, where: Pick<DOMWrapper<Element>, 'findAll'> = page) => {
  await where.findAll('button').find((one) => one.text() === text)?.trigger('click');
  await flushPromises();
};
const added = (copies: number, number: number, more = {}) => ({ id: 'l1', version: { file_id: 'gcode', number }, plate: null, copies, ...more });

describe('printing something later', () => {
  it('is one click in the window that prints again', async () => {
    let copies = 0;
    const { requests } = await show(project([GCODE]), '', { 'POST /projects/p1/planned': () => added(++copies, 2) });
    await press('Print again');
    await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true), PATIENCE);
    expect(dialog().text()).not.toContain('On the list');
    await press('Print later', dialog());
    expect(requests.at(-1)?.body).toEqual({ version: { file_id: 'gcode', number: 2 }, plate: null, copies: 1 });
    expect(dialog().text()).toContain('On the list, once');
    expect(useSession().planned).toBe(true);
    await press('Print later', dialog());
    expect(dialog().text()).toContain('On the list, 2 times');
    expect(dialog().get('a[href="/prints/planned"]').text()).toBe('See the list');
  });

  it('says why it was not kept', async () => {
    await show(project([GCODE]), '', { 'POST /projects/p1/planned': fail(409, 'journal_off') });
    await press('Print again');
    await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true), PATIENCE);
    await press('Print later', dialog());
    expect(dialog().get('[role="alert"]').text()).toContain('journal');
  });

  it('works before a file is sliced, on the page', async () => {
    const { wrapper, requests } = await show(project([MESH]), '', {
      'POST /projects/p1/planned': added(1, 1, { version: { file_id: 'arm', number: 1 } }),
    });
    expect(wrapper.get('.actions').text()).not.toContain('Print again');
    await press('Print later');
    expect(requests.at(-1)?.body).toMatchObject({ version: { file_id: 'arm', number: 1 }, plate: null });
    expect(wrapper.get('.actions').text()).toContain('On the list, once');
  });

  it('is not proposed to those who may only look', async () => {
    const { wrapper } = await show(project([MESH], { role: 'viewer' }));
    expect(wrapper.text()).not.toContain('Print later');
  });
});

describe('an address that prints again', () => {
  const opened = () => vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true), PATIENCE);

  it('opens the window on its version', async () => {
    await show(project([GCODE]), '?file=gcode&print=1');
    await opened();
    expect(dialog().text()).toContain('arm.gcode, v1');
    expect(router.currentRoute.value.query).toEqual({ file: 'gcode' });
  });

  it('opens it on its plate', async () => {
    await show(project([PLATES], { planned: [added(3, 1, { version: { file_id: 'lamp', number: 1 }, plate: 2 })] }), '?file=lamp&print=1.2');
    await opened();
    expect(dialog().text()).toContain('It takes 12 g.');
    expect(dialog().text()).toContain('On the list, 3 times');
  });

  it('shows the good version once its own is gone', async () => {
    await show(project([GCODE]), '?file=gcode&print=7');
    await opened();
    expect(dialog().text()).toContain('arm.gcode, v2');
  });

  it('only shows a file that is not sliced', async () => {
    const { wrapper } = await show(project([GCODE, MESH]), '?file=arm&print=1');
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(wrapper.get('h2').text()).toBe('arm.stl, v1');
  });
});
