import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { Cost, Print, Project, ProjectFile, Spool, Version, WorkedSettings } from '@/api/client';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import { lastTime, otherwise, printable, supplies, takes, usedBy } from '@/views/project/again';
import { currentOf } from '@/views/project/files';
import ProjectView from '@/views/project/ProjectView.vue';

import { EMPTY, fail, NOBODY, open, serve, TAKEN } from './server';

vi.mock('@/three/read', () => ({ formatOf: () => undefined }));

const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');
const PATIENCE = { timeout: 4000 };

const version = (number: number, more: Partial<Version> = {}): Version => ({
  number, size: 1000 * number, sha256: `hash-${number}`, sent_as: null, comment: '', created_at: `2026-12-1${number}T18:00:00Z`,
  author: 'owner', analysis: 'done', details: null, shape: null, picture: null, light: [], cost: null, side: 0, sources: [], ...more,
});
const plate = (number: number, more = {}) => ({
  number, name: '', seconds: 8280, grams: 38.4, layers: 320, objects: [], picture: false, pieces: [],
  filaments: [{ type: 'PETG', color: '#f0b010', grams: 38.4, metres: 12.8 }], ...more,
});
const SLICING = {
  profile: null, based_on: null, first_layer: 0.25, seam: null, walls: 4, top_layers: 5, bottom_layers: 3, infill: 25, pattern: 'gyroid',
  supports: 'tree', supports_manual: false, supports_angle: 30, supports_on_plate: false, brim: 'outer', brim_width: 5, raft: 0, extras: [],
  bed: null, outer_wall_speed: null, infill_speed: null, filaments: [{ type: 'PETG', profile: null, nozzle: 245, bed: 70 }], changed: [], others: {}, objects: [],
};
const details = (...plates: ReturnType<typeof plate>[]) => ({
  slicer: 'OrcaSlicer 2.5', printer: 'Workshop printer', nozzle: 0.4, layer_height: 0.2, plates, bed: [], personal: [], variants: [], photos: 0, slicing: SLICING,
}) as unknown as Version['details'];
const file = (id: string, name: string, role: ProjectFile['role'], versions: Version[], good: number | null = null): ProjectFile => ({
  id, name, role, color: null, cleaned: true, good, quantity: 1, yields: 1, versions,
});
const from = (number: number) => ({ sources: [{ file_id: 'arm', number }] });
const ARM = file('arm', 'arm.stl', 'mesh', [version(1), version(2), version(3)]);
const GCODE = file('gcode', 'arm.gcode', 'sliced', [version(1, { details: details(plate(1)), ...from(2) }), version(2, { details: details(plate(1)), ...from(3) })]);
const print = (id: string, more: Partial<Print> = {}): Print => ({
  id, printed_at: '2026-11-03T20:15:00Z', result: 'success', cause: null, version: { file_id: 'gcode', number: 1 }, file_name: 'arm.gcode', number: 1,
  plate: null, printer: 'Workshop printer', seconds: 8340, grams: 38.4, notes: 'Solid.', author: 'owner', photos: [], cost: null, failed_pieces: [], lost: null, lost_cost: null,
  spools: [{ id: '1', source: 'Spoolman', name: 'Halden Yellow', material: 'PETG', color: '#f0b010', look: null, grams: 38.4 }], ...more,
});
const project = (files: ProjectFile[], prints: Print[] = [], role: Project['role'] = 'owner'): Project => ({
  id: 'p1', title: 'Camera mount', description: '', status: 'active', role, tags: [], cover: null, folder: 'camera-mount', ...NOBODY, size: TAKEN,
  created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z', files, notes: [], photos: [], links: [], hardware: [], complete: EMPTY, made: null, planned: [], prints,
  members: [{ user_id: 'owner-id', username: 'owner', role: 'owner' }],
});
const spool = (id: string, more: Partial<Spool> = {}): Spool => ({
  id, number: id, name: 'Halden Yellow', brand: 'Halden', material: 'PETG', color: '#f0b010', look: null, left: 640, full: 1000, price_per_kg: null,
  location: 'Shelf 1', used_at: null, page: null, source: 'Spoolman', zero_price: false, ...more,
} as Spool);
const worth = (total: number): Cost => ({ total, currency: 'EUR', parts: { filament: total }, basis: {}, sale: null, filaments: [] });
const at = (one: ProjectFile, number: number) => ({ file: one, version: one.versions[number - 1] as Version });

async function click(text: string, where: Pick<DOMWrapper<Element>, 'findAll'> = page): Promise<void> {
  const button = where.findAll('button').find((one) => one.text() === text);
  if (!button) throw new Error(`no button "${text}"`);
  await button.trigger('click');
  await flushPromises();
}
async function show(of: Project, { routes = {}, query = '', features = [] as string[] } = {}) {
  const requests = serve({ 'GET /projects/p1': of, 'GET /prints': [], 'GET /prints/settings': [], ...routes });
  await router.push(`/projects/p1${query}`);
  const wrapper = await open(ProjectView, {}, 'used');
  useSession().features = features as never;
  await flushPromises();
  return { wrapper, requests };
}
beforeEach(async () => {
  // The pages before this one ask who is there.
  setActivePinia(createPinia());
  await router.push('/');
});
const reprint = async () => {
  await click('Print again');
  await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true), PATIENCE);
  await flushPromises();
};

describe('the good version', () => {
  it('is the last one until someone chooses, and again once it is deleted', () => {
    expect(currentOf(ARM)?.number).toBe(3);
    expect(currentOf({ ...ARM, good: 2 })?.number).toBe(2);
    expect(currentOf({ ...ARM, good: 9 })?.number).toBe(3);
  });

  it('opens first, says so, and is changed with a box', async () => {
    const chosen = { ...ARM, good: 2 };
    const { wrapper, requests } = await show(project([chosen]), {
      routes: { 'PUT /projects/p1/files/arm/good': (body: unknown) => ({ ...ARM, good: (body as { number: number | null }).number }) },
    });
    expect(wrapper.get('h2').text()).toBe('arm.stl, v2');
    expect(wrapper.get('.list .about').text()).toContain('v2');
    const box = () => wrapper.get('[role="checkbox"]');
    expect(box().attributes('aria-checked')).toBe('true');
    expect(wrapper.text()).toContain('The one to share and to print.');
    // Its mark in the band, where the others have none.
    expect(wrapper.findAll('.band li').map((one) => one.text().includes('The good version'))).toEqual([false, true, false]);

    await wrapper.findAll('.band button')[2]?.trigger('click');
    expect(box().attributes('aria-checked')).toBe('false');
    expect(wrapper.text()).toContain('For now, it is v2.');
    await box().trigger('click');
    await flushPromises();
    expect(requests.at(-1)?.body).toEqual({ number: 3 });
    expect(wrapper.text()).toContain('The one to share and to print.');
    // Back to the last one, whichever comes next.
    await box().trigger('click');
    await flushPromises();
    expect(requests.at(-1)?.body).toEqual({ number: null });
    expect(wrapper.text()).toContain('For now, it is this one, because it is the last.');
    await wrapper.findAll('.band button')[0]?.trigger('click');
    expect(wrapper.text()).toContain('For now, it is v3, because it is the last.');
  });

  it('is only a choice between several, for those who may change the project', async () => {
    const single = await show(project([file('arm', 'arm.stl', 'mesh', [version(1)])]));
    expect(single.wrapper.find('[role="checkbox"]').exists()).toBe(false);
    single.wrapper.unmount();
    const { wrapper } = await show(project([{ ...ARM, good: 2 }], [], 'viewer'));
    expect(wrapper.find('[role="checkbox"]').exists()).toBe(false);
    expect(wrapper.get('.band').text()).toContain('The good version');
  });

  it('leaves on screen the version whose comment is corrected, or that comes back', async () => {
    const chosen = { ...ARM, good: 1 };
    const restored = { ...chosen, versions: [...ARM.versions, version(4)] };
    let now = chosen;
    const { wrapper } = await show(project([chosen]), {
      routes: {
        'GET /projects/p1': () => project([now]),
        'PATCH /projects/p1/files/arm/versions/2': chosen,
        'POST /projects/p1/files/arm/versions/2/restore': () => (now = restored),
      },
    });
    const menu = async (label: string) => {
      await wrapper.get('button[aria-label="Actions on arm.stl"]').trigger('click');
      await flushPromises();
      await page.findAll('[role="menuitem"]').find((one) => one.text() === label)?.trigger('click');
      await flushPromises();
    };
    await wrapper.findAll('.band button')[1]?.trigger('click');
    await menu('Change the comment');
    await dialog().get('form').trigger('submit');
    await flushPromises();
    expect(wrapper.get('.panel h2').text()).toBe('arm.stl, v2');
    await menu('Restore this version');
    expect(wrapper.get('.panel h2').text()).toBe('arm.stl, v4');
  });

  it('is proposed after a good print, for what it was sliced from too', async () => {
    const files = [{ ...ARM, good: 1 }, GCODE];
    const { requests } = await show(project(files), {
      query: '?file=gcode',
      routes: { 'POST /projects/p1/prints': { id: 'new' }, 'PUT /projects/p1/files/arm/good': { ...ARM, good: 3 } },
    });
    await click('Write a print down');
    const box = () => dialog().find('[role="checkbox"]');
    // The sliced file itself is the last one already.
    expect(dialog().findAll('[role="checkbox"]')).toHaveLength(1);
    expect(dialog().text()).toContain('The good version of arm.stl is v3');
    expect(dialog().text()).toContain('For now, it is v1.');
    // Never by itself.
    expect(box().attributes('aria-checked')).toBe('false');
    await dialog().get('input[value="failed"]').setValue();
    expect(box().exists()).toBe(false);
    await dialog().get('input[value="success"]').setValue();
    await box().trigger('click');
    await box().trigger('click');
    await box().trigger('click');
    await dialog().get('form').trigger('submit');
    await flushPromises();
    const sent = requests.filter(({ route }) => !route.startsWith('GET')).map(({ route, body }) => [route, (body as { number?: number }).number]);
    expect(sent).toEqual([['POST /projects/p1/prints', undefined], ['PUT /projects/p1/files/arm/good', 3]]);
  });
});

describe('printing again', () => {
  it('finds what the printer gets', () => {
    const all = project([ARM, GCODE], [print('a')]);
    expect(printable(all, at(GCODE, 2))).toEqual(at(GCODE, 2));
    // Sliced from it.
    expect(printable(all, at(ARM, 2))).toEqual(at(GCODE, 1));
    expect(printable(all, at(ARM, 3))).toEqual(at(GCODE, 2));
    expect(printable(all, at(ARM, 1))).toBeUndefined();
    // Printed, and what the printer got was not kept.
    const kept = project([ARM], [print('b', { version: { file_id: 'arm', number: 1 } })]);
    expect(printable(kept, at(ARM, 1))).toEqual(at(ARM, 1));
  });

  it('prefers what came out well, then the good version of it', () => {
    const three = file('gcode', 'arm.gcode', 'sliced', [1, 2, 3].map((number) => version(number, { details: details(plate(1)), ...from(3) })));
    const well = project([ARM, three], [print('a', { version: { file_id: 'gcode', number: 2 } })]);
    expect(printable(well, at(ARM, 3))?.version.number).toBe(2);
    expect(printable(project([ARM, three]), at(ARM, 3))?.version.number).toBe(3);
    const chosen = { ...three, good: 1 };
    expect(printable(project([ARM, chosen]), at(ARM, 3))?.version.number).toBe(1);
  });

  it('remembers the last time that went well, of the same plate', () => {
    const two = file('gcode', 'arm.gcode', 'sliced', [version(1, { details: details(plate(1), plate(2)) })]);
    const all = project([two], [print('a', { plate: 1 }), print('b', { plate: 2 }), print('c', { plate: 1, result: 'failed' })]);
    expect(lastTime(all, at(two, 1), 1)?.id).toBe('a');
    expect(lastTime(all, at(two, 1), 2)?.id).toBe('b');
    const failed = project([two], [print('c', { plate: 1, result: 'failed' })]);
    expect(lastTime(failed, at(two, 1), 1)?.id).toBe('c');
    expect(lastTime(failed, at(two, 1), 2)).toBeUndefined();
  });

  it('takes the spool of the last time, or one like it, and says when it is too light', () => {
    const rows = usedBy(print('a'));
    expect(rows).toMatchObject([{ material: 'PETG', grams: '38.4', kept: { id: '1' } }]);
    // A part of it came from no spool: the file knows better.
    expect(usedBy(print('a', { grams: 60 }))).toEqual([]);
    expect(usedBy(print('a', { spools: [] }))).toEqual([]);
    const told = (...spools: Spool[]) => supplies(rows, spools).map(({ spool: one, missing, instead }) => [one?.id, Math.round(missing), instead?.id]);
    expect(told(spool('2'), spool('1'))).toEqual([['1', 0, undefined]]);
    expect(told(spool('1', { left: 26 }), spool('2'))).toEqual([['1', 12, '2']]);
    expect(told(spool('1', { left: 26 }), spool('3', { material: 'PLA' }))).toEqual([['1', 12, undefined]]);
    // Gone from its manager: another one of the same filament, that has enough when there is one.
    expect(told(spool('2', { left: 5 }), spool('4'))).toEqual([['4', 0, undefined]]);
    expect(told(spool('2', { left: 5 }))).toEqual([['2', 33, undefined]]);
    expect(told(spool('5', { left: null }))).toEqual([['5', 0, undefined]]);
    expect(told(spool('6', { color: '#0000ff' }))).toEqual([[undefined, 0, undefined]]);
  });

  it('does not take the weight of a print that failed for what is needed', () => {
    const file = plate(1) as never;
    const bare = plate(1, { filaments: [], grams: null }) as never;
    const failed = print('a', { result: 'failed', grams: 12, spools: [{ ...print('a').spools[0], grams: 12 } as never] });
    expect(takes(file, failed)).toMatchObject([{ material: 'PETG', grams: '38.4' }]);
    expect(takes(bare, failed)).toMatchObject([{ material: 'PETG', grams: '', kept: { id: '1' } }]);
    expect(takes(undefined, { ...failed, spools: [] })).toMatchObject([{ material: null, grams: '' }]);
    expect(takes(undefined, print('a', { spools: [] }))).toMatchObject([{ material: null, grams: '38.4' }]);
    expect(takes(file, print('a', { grams: 40, spools: [{ ...print('a').spools[0], grams: 40 } as never] }))).toMatchObject([{ grams: '40' }]);
    // Its spool, and how much is left on it, without a verdict.
    expect(supplies(takes(bare, failed), [spool('1', { left: 3 })])).toMatchObject([{ spool: { id: '1' }, missing: 0 }]);
  });

  it('answers everything in one window, from the object as from its sliced file', async () => {
    const sliced = file('gcode', 'arm.gcode', 'sliced', [version(1, { details: details(plate(1)), cost: worth(2.67), ...from(3) })]);
    await show(project([ARM, sliced], [print('a')]), {
      features: ['filament_source'], routes: { 'GET /spools': [spool('1', { left: 26 }), spool('2', { left: 1000, location: null })] },
    });
    await reprint();
    const text = dialog().text();
    expect(text).toContain('arm.gcode, v1, for Workshop printer');
    expect(text).toContain('Solid.');
    expect(text).toContain('Halden Yellow, PETG');
    expect(text).toContain('12 g is missing');
    expect(text).toContain('It takes 38 g, the spool has 26 g. Shelf 1. Another one has enough: Halden Yellow, 1 kg.');
    const settings = dialog().findAll('dl > div').map((one) => one.text());
    expect(settings).toEqual(['Layer0.2 mm', 'Walls4', 'Infill25% gyroid', 'SupportsYes tree', 'Brim5 mm', 'Nozzle and bed245 °C / 70 °C']);
    expect(text).toContain('2 h 19 min last time, €2.67');
    expect(dialog().get('a').attributes('href')).toBe('/api/v1/projects/p1/files/gcode/versions/1/content');

    // Written down as what was printed, and not as what the page shows.
    await click('Write a print down', dialog());
    await vi.waitFor(() => expect(dialog().get('h2').text()).toBe('Write a print down'), PATIENCE);
    expect(dialog().get('summary').text()).toContain('arm.gcode, v1');
  });

  it('shows the object when the slicer gave no picture', async () => {
    const drawn: Version = { ...version(3), picture: { width: 800, height: 600, scale: 0.25, color: '#f0b010', side: 0, tag: 'aaaa' } };
    const mesh = file('arm', 'arm.stl', 'mesh', [drawn]);
    const { wrapper } = await show(project([mesh, { ...GCODE, versions: [version(2, { details: details(plate(1)), ...from(3) })] }]), { query: '?file=gcode' });
    await reprint();
    expect(dialog().get('.picture img').attributes('src')).toContain('/files/arm/versions/3/picture');
    wrapper.unmount();
    // Nothing at all to show: the plate where it would stand.
    await show(project([GCODE]), { query: '?file=gcode' });
    await reprint();
    expect(dialog().find('.picture svg').exists()).toBe(true);
  });

  it('says what the file expects, plate by plate, when nothing was written down', async () => {
    const two = file('gcode', 'arm.gcode.3mf', 'sliced', [version(1, { cost: worth(5), details: details(plate(1), plate(2, { name: 'Lid', seconds: 3600 })) }), version(2)], 2);
    await show(project([two]), { query: '?file=gcode' });
    await page.findAll('.band button')[0]?.trigger('click');
    await reprint();
    expect(dialog().text()).toContain('This is not the good version: that one is v2.');
    expect(dialog().text()).toContain('No print was written down.');
    expect(dialog().text()).toContain('2 h 18 min expected, €5.00 for the 2 plates');
    // Without a manager of spools, what it takes and no more.
    expect(dialog().text()).toContain('It takes 38 g.');
    expect(dialog().text()).not.toContain('No spool');
  });

  it('says where the plate that is printed stops, and what else to expect', async () => {
    const stops = [{ kind: 'pause', height: 2.4, message: 'Put the magnet in' }, { kind: 'filament', height: 4, message: null }, { kind: 'gcode', height: 5, message: null }];
    const two = file('gcode', 'arm.gcode.3mf', 'sliced', [version(1, { details: details(plate(1, { supports: false }), plate(2, { stops })) })]);
    await show(project([two]), { query: '?file=gcode' });
    await reprint();
    const said = () => dialog().findAll('dl > div').map((one) => one.text());
    expect(said()).toContain('SupportsYes tree, none printed');
    expect(said().join()).not.toContain('Pause');
    await dialog().get('select').setValue('2');
    // What the printer does by itself needs nobody.
    expect(said().slice(-2)).toEqual(['Pauseat 2.4 mm (Put the magnet in)', 'Filament changeat 4 mm']);
  });

  it('is still useful without the spools, and without a sliced file', async () => {
    const bare = print('b', { version: { file_id: 'arm', number: 3 }, result: 'failed', cause: 'adhesion', notes: '', printer: 'U1' });
    await show(project([ARM], [bare]), { features: ['filament_source'], routes: { 'GET /spools': fail(502, 'integration_failed') } });
    await reprint();
    expect(dialog().text()).toContain('arm.stl, v3, for U1');
    expect(dialog().text()).toContain('Came off the plate');
    await vi.waitFor(() => expect(dialog().text()).toContain('The spools do not answer'), PATIENCE);
    expect(dialog().text()).toContain('Halden Yellow, PETG');
    expect(dialog().text()).not.toContain('It takes');
    // The time of a print that failed is not the one it takes.
    expect(dialog().text()).not.toContain('Time');
  });

  it.each([
    [44, 'Barely enough is left'],
    [640, 'Enough is left'],
    [null, undefined],
  ])('tells whether %s g are enough', async (left, says) => {
    await show(project([GCODE], [print('a')]), { query: '?file=gcode', features: ['filament_source'], routes: { 'GET /spools': [spool('1', { left })] } });
    await reprint();
    expect(dialog().find('.answers .status').exists()).toBe(!!says);
    if (says) expect(dialog().get('.answers .status').text()).toBe(says);
  });

  const worked = (nozzle: number, more: Partial<WorkedSettings> = {}): WorkedSettings => ({
    printer: 'Workshop printer', nozzle, bed: 70, surface: null, prints: 3, profile: null, printed_at: '2026-12-01T10:00:00Z', project_id: 'p9', project: 'Vase', ...more,
  });

  it('knows when a filament only went well at other temperatures', () => {
    const asks = details(plate(1)) as NonNullable<Version['details']>;
    const best = (...all: WorkedSettings[]) => otherwise(all, asks, 'PETG')?.best.nozzle;
    expect(best()).toBeUndefined();
    expect(best(worked(235), worked(230))).toBe(235);
    // It did at those of the file too, once is enough.
    expect(best(worked(235), worked(245, { prints: 1 }))).toBeUndefined();
    expect(best(worked(235), worked(245, { bed: null }))).toBeUndefined();
    expect(best(worked(245, { bed: 80 }))).toBe(245);
    // Another printer is not as hot at the same number.
    expect(best(worked(235, { printer: 'U1' }))).toBeUndefined();
    expect(best(worked(235, { printer: null }))).toBe(235);
    expect(otherwise([worked(235)], { ...asks, slicing: null }, 'PETG')).toBeUndefined();
    // Of two filaments, the one of the same material.
    const loaded = [...(asks.slicing?.filaments ?? []), { type: 'PLA', profile: null, nozzle: 215, bed: 55 }];
    const two = { ...asks, slicing: { ...asks.slicing, filaments: loaded } } as typeof asks;
    expect(otherwise([worked(235)], two, 'pla')?.own.nozzle).toBe(215);
    expect(otherwise([worked(235)], two, 'ABS')).toBeUndefined();
  });

  it('reminds of the settings that went well with the filament', async () => {
    const { requests } = await show(project([GCODE], [print('a', { result: 'failed' })]), {
      query: '?file=gcode', features: ['filament_source'], routes: { 'GET /spools': [spool('1')], 'GET /prints/settings': [worked(235)] },
    });
    await reprint();
    await vi.waitFor(() => expect(dialog().text()).toContain('With this filament, 3 prints went well at 235 °C, bed 70 °C. This file asks for 245 °C, bed 70 °C.'), PATIENCE);
    const asked = requests.filter(({ route }) => route === 'GET /prints/settings');
    expect(asked.map(({ query }) => query.toString())).toEqual(['name=Halden+Yellow&material=PETG']);
  });

  it('says nothing of them when they do not come', async () => {
    await show(project([GCODE]), {
      query: '?file=gcode', features: ['filament_source'], routes: { 'GET /spools': [spool('1')], 'GET /prints/settings': fail(500, 'internal') },
    });
    await reprint();
    expect(dialog().text()).toContain('Halden Yellow, PETG');
    expect(dialog().text()).not.toContain('With this filament');
  });

  it('is not offered for what was never sliced nor printed', async () => {
    const { wrapper } = await show(project([ARM]));
    expect(wrapper.findAll('button').map((one) => one.text())).not.toContain('Print again');
  });
});
