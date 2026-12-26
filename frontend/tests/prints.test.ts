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

import { agree, EMPTY, fail, NOBODY, open, serve, signedIn, TAKEN } from './server';

vi.mock('@/three/read', () => ({ formatOf: () => undefined }));
vi.mock('@/photo', () => ({ redraw: vi.fn() }));

const page = new DOMWrapper(document.body);
const PATIENCE = { timeout: 4000 };
const dialog = () => page.get('[role="dialog"]');

const PRINT: Print = {
  id: 'pr1', printed_at: '2026-12-20T17:30:00Z', result: 'failed', cause: 'adhesion',
  version: { file_id: 'plate', number: 1 }, file_name: 'plate.gcode.3mf', number: 1, plate: null,
  printer: 'Snapmaker U1', seconds: 9360, grams: 41.2, notes: 'A corner lifted.', author: 'owner',
  photos: ['ph1'], spools: [], cost: null, failed_pieces: [], lost: null, lost_cost: null,
};
const plate = (number: number, seconds: number, grams: number) => ({
  number, name: '', seconds, grams, layers: null, filaments: [], objects: [], picture: false, pieces: [],
});
const PROJECT: Project = {
  id: 'p1', title: 'Camera mount', description: '', status: 'active', role: 'owner', tags: [],
  cover: null, folder: 'camera-mount', ...NOBODY, size: TAKEN, created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z',
  notes: [], links: [], hardware: [], complete: EMPTY, made: null, planned: [], prints: [PRINT],
  photos: [{ id: 'ph1', caption: '', width: 8, height: 6, framing: 50, print_id: 'pr1' }],
  members: [{ user_id: 'owner-id', username: 'owner', role: 'owner' }],
  files: [
    {
      id: 'plate', name: 'plate.gcode.3mf', role: 'sliced', color: null, cleaned: true, good: null, quantity: 1, yields: 1,
      versions: [
        {
          number: 1, size: 1000, sha256: 'x', comment: '', sent_as: null, created_at: '2026-12-21T18:00:00Z',
          author: 'owner', analysis: 'done', shape: null, picture: null, light: [], cost: null, side: 0, sources: [],
          details: {
            slicer: 'OrcaSlicer', printer: 'Bambu Lab A1 mini', nozzle: 0.4, layer_height: 0.2,
            plates: [plate(1, 9360, 41.2), plate(2, 1800, 5)], bed: [], personal: [], variants: [], photos: 0,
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
    const spool = { id: '1', source: 'Spoolman', name: 'Prusament Orange', material: 'PETG', color: '#f0b010', look: null, grams: 41.2 };
    const print: Print = {
      ...PRINT, cost: { total: 1.3, currency: 'EUR', parts: { filament: 1.3 }, basis: {}, sale: null, filaments: [] },
      spools: [spool, { ...spool, id: '2', name: 'Galaxy' }],
    };
    const { wrapper } = await openProject({ 'GET /projects/p1': { ...PROJECT, prints: [print] } });
    expect(wrapper.text()).toContain('41 g, cost \u20ac1.30');
    expect(wrapper.text()).toContain('Galaxy, 41 g');
  });

  it('says what the cost of a print is made of, from its line and from the window that corrects it', async () => {
    const cost: Print['cost'] = {
      total: 2.96, currency: 'EUR', parts: { filament: 0.36, machine: 0.1, preparation: 2.5 }, filaments: [],
      // What it was worth that day is kept, but a print says what it cost.
      sale: { price: 4.18, before_tax: 3.48, margin: 0.52, tax: 0.7 },
      basis: { seconds: 4500, grams: 23, filament_price: 15.5, machine_price: 0.08, minutes: 10, hourly_price: 15 },
    };
    const print: Print = { ...PRINT, file_name: 'eyes.gcode', number: 1, version: null, cost };
    const { wrapper } = await openProject({ 'GET /projects/p1': { ...PROJECT, prints: [print] } });
    const windows = () => page.findAll('[role="dialog"]');
    const said = () => windows().at(-1)?.findAll('dl > div').map((line) => line.findAll('dt, dd').map((one) => one.text().replace(/\u00a0/g, ' ')));
    const lines = [
      ['Filament', '€0.36', '23 g at €15.50 a kilogram'],
      ['Wear of the printer', '€0.10', '1 h 15 min at €0.08 an hour'],
      ['Preparation', '€2.50', '10 min of your work at €15.00 an hour'],
      ['Total cost', '€2.96'],
    ];
    // Nothing is made for a window that nobody opened.
    expect(windows()).toHaveLength(0);
    await wrapper.get('[aria-label="cost €2.96: eyes.gcode, v1"]').trigger('click');
    await flushPromises();
    expect(windows().at(-1)?.text()).toContain('eyes.gcode, v1: 23 g, 1 h 15 min');
    expect(said()).toEqual(lines);
    await windows().at(-1)?.trigger('keydown', { key: 'Escape' });
    await flushPromises();
    expect(windows()).toHaveLength(0);

    await wrapper.get('[aria-label^="Change: eyes.gcode"]').trigger('click');
    await flushPromises();
    expect(windows().at(-1)?.get('.cost').text().replace(/\s+/g, ' ')).toBe('Cost€2.96See the detailsWorked out again when you save.');
    await windows().at(-1)?.get('.cost button').trigger('click');
    await flushPromises();
    // Over the form, which stays.
    expect(windows()).toHaveLength(2);
    expect(said()).toEqual(lines);
  });

  it('only gives the total of a print that came without its details', async () => {
    const print: Print = { ...PRINT, cost: { total: 1.3, currency: 'EUR', parts: {}, basis: {}, sale: null, filaments: [] } };
    const { wrapper } = await openProject({ 'GET /projects/p1': { ...PROJECT, prints: [print] } });
    expect(wrapper.text()).toContain('cost €1.30');
    expect(wrapper.find('[aria-haspopup="dialog"][aria-label^="cost"]').exists()).toBe(false);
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

describe('what a project cost', () => {
  const spent = (total: number, currency = 'EUR') => ({ total, currency, parts: { filament: total }, basis: {}, sale: null, filaments: [] });
  let costs = false;
  beforeEach(() => void (costs = false));
  /** As the server says it: all of a print that failed is lost, and so is a partial one that says no more. */
  const told = (id: string, result: Print['result'], cost: Print['cost'], more: Partial<Print> = {}): Print =>
    ({ ...PRINT, id, result, cause: null, cost, lost_cost: cost && (result === 'success' ? 0 : cost.total), seconds: 3600, grams: 20, photos: [], ...more });
  const show = async (prints: Print[], more: Partial<Project> = {}, routes = {}) => {
    const { wrapper } = await openProject({ 'GET /projects/p1': { ...PROJECT, ...more, prints }, ...routes });
    if (costs) useSession().features = ['cost_provider'];
    await flushPromises();
    const card = wrapper.find('.spent');
    return { wrapper, card, lines: card.exists() ? card.findAll('.head, li, .spent > .muted').map((one) => one.text()) : [] };
  };

  it('is told apart from what the tries cost', async () => {
    const { card, lines } = await show([
      told('a', 'failed', spent(0.86)), told('b', 'partial', spent(2.41)), told('c', 'success', spent(2.67)), told('d', 'success', spent(6.46)),
    ]);
    expect(lines).toEqual([
      'Spent in all€12.404 prints, 4 h 00 min, 80 gSee the details', '€9.13for objects that came out well', '€3.271 partial print, 1 failed print',
    ]);
    expect(card.findAll('.bar span').map((one) => [one.classes('lost'), one.attributes('style')])).toEqual([
      [false, expect.stringContaining('73.6')], [true, expect.stringContaining('26.3')],
    ]);
  });

  it('compares nothing when all of them went the same way', async () => {
    const good = await show([told('a', 'success', spent(1)), told('b', 'success', spent(2))]);
    expect(good.lines).toEqual(['Spent in all€3.002 prints, 2 h 00 min, 40 gSee the details']);
    good.wrapper.unmount();
    const { card, lines } = await show([told('a', 'failed', spent(1)), told('b', 'failed', spent(2))]);
    expect(lines.slice(1)).toEqual(['€3.002 failed prints']);
    expect(card.findAll('.bar span')).toHaveLength(1);
  });

  it('only counts the objects that failed of a partial print, and says what one came to', async () => {
    const pieces = [{ label: 'A', name: 'hips' }, { label: 'B', name: 'arms' }];
    const prints = [
      told('a', 'success', spent(1.81)), told('b', 'partial', spent(5.98), { failed_pieces: pieces, lost: 5, lost_cost: 0.77 }), told('c', 'success', spent(6.44)),
    ];
    const made = { objects: 2, each: 7.12, currency: 'EUR', missing: [] };
    const first = await show(prints, { made });
    expect(first.lines).toEqual([
      'One object comes to€7.122 complete objects', 'Spent in all€14.233 prints, 3 h 00 min, 60 gSee the details',
      '€13.46for objects that came out well', '€0.772 objects failed',
    ]);
    first.wrapper.unmount();
    const bought = await show(prints, { made: { ...made, objects: 1 }, complete: { ...EMPTY, hardware: 2 } });
    expect(bought.lines[0]).toBe('One object comes to€7.121 complete object, without the hardware');
  });

  it('says what the first object waits for, and leads to what it takes', async () => {
    const prints = [told('a', 'success', spent(1)), told('b', 'success', spent(2))];
    const part = (name: string | null, more = {}) => ({ name, file: 'chest.gcode', plate: null, ...more });
    const waits = async (...missing: ReturnType<typeof part>[]) => {
      const { wrapper, lines } = await show(prints, { made: { objects: 0, each: null, currency: 'EUR', missing } });
      return { wrapper, line: lines[0] };
    };
    const { wrapper, line } = await waits(part('hips'), part('hips'), part(null), part(null, { file: 'box.gcode.3mf', plate: 2 }));
    expect(line).toBe('Complete objectNoneMissing: hips, chest.gcode, and box.gcode.3mf (plate 2)See what it takes');
    const there = vi.fn();
    page.get('#complete').element.scrollIntoView = there;
    await click('See what it takes');
    expect(there).toHaveBeenCalledWith({ block: 'start' });
    expect(document.activeElement?.id).toBe('complete');
    wrapper.unmount();
    const many = await waits(...['a', 'b', 'c', 'd', 'e', 'f'].map((name) => part(name)));
    expect(many.line).toContain('Missing: a, b, c, d and 2 others');
  });

  it('says what all of it is made of', async () => {
    const cost = (filament: number, grams: number) => ({
      ...spent(filament + 2.5), parts: { filament, preparation: 2.5 }, basis: { grams, filament_price: 20, minutes: 10, hourly_price: 15 },
    });
    const { card } = await show([told('a', 'success', cost(0.4, 20)), told('b', 'failed', cost(1, 50))]);
    await card.get('.see button').trigger('click');
    await flushPromises();
    const window = page.get('[role="dialog"]');
    expect(window.text()).toContain('Spent in all: 70 g');
    expect(window.findAll('dl > div').map((line) => line.findAll('dt, dd').map((one) => one.text().replace(/\u00a0/g, ' ')))).toEqual([
      ['Filament', '€1.40', '70 g at €20.00 a kilogram'],
      ['Preparation', '€5.00', '20 min of your work at €15.00 an hour'],
      ['Total cost', '€6.40'],
    ]);
  });

  it('counts the objects whose cost nobody knows', async () => {
    const { lines } = await show([told('a', 'success', spent(1)), told('b', 'success', null)], {
      made: { objects: 1, each: null, currency: 'EUR', missing: [] },
    });
    expect(lines[0]).toBe('Complete object1cost unknown');
  });

  it('works out what a print came to that was written down without a cost', async () => {
    costs = true;
    const prints = [told('a', 'success', null), told('b', 'success', spent(2)), told('c', 'failed', null, { seconds: null, grams: null })];
    let refused = true;
    const { wrapper, card, lines } = await show(prints, {}, {
      'GET /projects/p1': () => ({ ...PROJECT, prints: refused ? prints : prints.with(0, told('a', 'success', spent(1))) }),
      'POST /projects/p1/prints/costs': () => (refused ? fail(409, 'journal_off') : undefined),
    });
    expect(lines.at(-1)).toBe('2 prints have no cost in EUR, and are not in these amounts. Work out the cost with the prices of today');
    await click('Work out the cost with the prices of today');
    expect(card.get('[role="alert"]').text()).toContain('The print journal is switched off');
    refused = false;
    await click('Work out the cost with the prices of today');
    expect(card.text()).toContain('€3.00');
    // The last one says neither how long nor how much: nothing can work it out.
    expect(card.get('.spent > .muted').text()).toBe('1 print has no cost in EUR, and is not in these amounts.');
    expect(document.activeElement).toBe(card.element);
    wrapper.unmount();

    // None of them has one: costs were switched on afterwards.
    const none = await show([told('a', 'success', null), told('b', 'failed', null)]);
    expect(none.lines).toEqual(['2 prints have no cost. Work out the cost with the prices of today']);
    none.wrapper.unmount();
    // Whoever only reads can do nothing about it.
    expect((await show([told('a', 'success', null), told('b', 'failed', null)], { role: 'viewer' })).card.exists()).toBe(false);
  });

  it('says what it could not count, and never adds two currencies up', async () => {
    const { lines } = await show([
      told('a', 'success', spent(9, 'USD')), told('b', 'success', null), told('c', 'success', spent(2)), told('d', 'failed', spent(1), { grams: null }),
    ]);
    // Without the weight of one of them, a total would be wrong.
    expect(lines[0]).toBe('Spent in all€3.002 prints, 2 h 00 minSee the details');
    expect(lines.at(-1)).toBe('2 prints have no cost in EUR, and are not in these amounts.');
  });

  it.each([
    ['a single print', [told('a', 'success', spent(1))]],
    ['prints without a cost', [told('a', 'success', null), told('b', 'failed', null)]],
    ['prints that cost nothing', [told('a', 'success', spent(0)), told('b', 'failed', spent(0))]],
  ])('says nothing of %s', async (_, prints) => {
    expect((await show(prints)).card.exists()).toBe(false);
  });
});

describe('a long journal', () => {
  const many = (count: number) => Array.from({ length: count }, (_, at) => ({ ...PRINT, id: `n${at}`, photos: [] }));
  const lines = () => page.findAll('[id^="print-"]').map((one) => one.element.id);

  it('shows the last prints, then all of them', async () => {
    const { wrapper } = await openProject({ 'GET /projects/p1': { ...PROJECT, prints: many(10) } });
    expect(lines()).toEqual(['print-n9', 'print-n8', 'print-n7', 'print-n6']);
    await click('Show all 10 prints');
    expect(lines()).toHaveLength(10);
    expect(wrapper.text()).not.toContain('Show all 10 prints');
  });

  it('does not hide a single one', async () => {
    const { wrapper } = await openProject({ 'GET /projects/p1': { ...PROJECT, prints: many(5) } });
    expect(lines()).toHaveLength(5);
    expect(wrapper.text()).not.toContain('Show all');
  });

  it('unfolds for the print of a file, and folds again in another project', async () => {
    const [first, ...others] = many(8).map((one) => ({ ...one, version: null }));
    const prints = [{ ...first, version: PRINT.version }, ...others];
    await openProject({
      'GET /projects/p1': { ...PROJECT, prints },
      'GET /projects/p2': { ...PROJECT, id: 'p2', prints },
    });
    expect(lines()).toHaveLength(4);
    await click('See the print');
    expect(lines()).toHaveLength(8);
    expect(document.activeElement?.id).toBe('print-n0');
    await router.push('/projects/p2');
    await flushPromises();
    expect(lines()).toHaveLength(4);
  });
});

describe('what came of a file', () => {
  const GOOD: Print = { ...PRINT, id: 'pr2', result: 'success', cause: null, printed_at: '2026-12-23T12:00:00Z', photos: [] };
  const withPlates = (plates: ReturnType<typeof plate>[]): Project => {
    const project = structuredClone(PROJECT);
    const details = project.files[0]?.versions[0]?.details;
    if (details) details.plates = plates;
    return project;
  };
  const show = async (project: Project, prints: Print[]) => {
    const { wrapper } = await openProject({ 'GET /projects/p1': { ...project, prints } });
    const card = wrapper.find('.printed');
    return { wrapper, card, lines: card.exists() ? card.findAll('.head > *, .printed > :not(.head)').map((one) => one.text()) : [] };
  };
  const marks = (wrapper: { findAll: typeof page.findAll }) => wrapper.findAll('.plates li').map((one) => one.find('.status').exists());

  it('stands next to what the slicer expected, and leads to the journal', async () => {
    const { wrapper, card, lines } = await show(withPlates([plate(1, 1352, 4.89)]), [{ ...GOOD, seconds: 2077, grams: 5.83 }]);
    expect(lines).toEqual(['Good', 'Dec 23, 2026', '35 min, 5.8 g', '12 min and 0.9 g more than expected', 'See the print']);
    const names = wrapper.findAll('dt').map((one) => one.text());
    expect(names).toEqual(expect.arrayContaining(['Expected time', 'Expected filament']));
    expect(wrapper.get('.plates li').text()).toContain('Printed on Dec 23, 2026');

    const look = vi.fn();
    Element.prototype.scrollIntoView = look;
    await card.get('button').trigger('click');
    expect(document.activeElement?.id).toBe('print-pr2');
    expect(look).toHaveBeenCalledOnce();
  });

  it('is shown in the journal of the project, after the notes', async () => {
    const drawn = withPlates([{ ...plate(1, 1352, 4.89), picture: true }, { ...plate(2, 60, 1), picture: true }]);
    const on = (id: string, more: Partial<Print>) => ({ ...GOOD, id, plate: null, ...more });
    const { wrapper } = await show(drawn, [
      on('a', { plate: 2 }), on('b', {}), on('c', { plate: 9 }), on('d', { version: null }), on('e', { version: { file_id: 'plate', number: 8 } }),
    ]);
    const titles = wrapper.findAll('.sections h2').map((one) => one.text());
    expect(titles.indexOf('Notes')).toBeLessThan(titles.indexOf('Prints'));
    // Its plate, or else the first one that has a picture. Nothing of a file or a version that is gone.
    const shown = ['a', 'b', 'c', 'd', 'e'].map((id) => {
      const picture = wrapper.get(`#print-${id}`).element.closest('li')?.querySelector('.picture img');
      return picture?.getAttribute('src')?.split('/').at(-1);
    });
    expect(shown).toEqual(['picture?plate=2', 'picture?plate=1', 'picture?plate=1', undefined, undefined]);
    // No column of empty plates when none of them has one.
    expect((await show(withPlates([plate(1, 1352, 4.89)]), [on('a', {})])).wrapper.find('.sections .picture').exists()).toBe(false);
  });

  it('is told plate by plate, from the last print that went well', async () => {
    const { wrapper, lines } = await show(PROJECT, [
      PRINT,
      { ...GOOD, id: 'pr3', plate: 2, seconds: 1200, grams: 4 },
      { ...GOOD, plate: 2, seconds: 1500, grams: 6 },
      { ...PRINT, id: 'pr4', plate: 1, printed_at: '2026-12-24T12:00:00Z' },
    ]);
    expect(lines).toEqual([
      'Good', 'Dec 23, 2026', 'Plate 2, 25 min, 6 g', '1 g more than expected, 5 min less than expected',
      '4 prints, 2 failed', 'See the prints',
    ]);
    expect(marks(wrapper)).toEqual([false, true]);
  });

  it('claims nothing when the numbers are those of the file', async () => {
    // Written down by hand, to the minute.
    const byHand = await show(withPlates([plate(1, 1352, 41.2)]), [{ ...GOOD, seconds: 1380, grams: 41 }]);
    expect(byHand.lines).toEqual(['Good', 'Dec 23, 2026', '23 min, 41 g', 'See the print']);
  });

  it('does not compare a print that does not say its plate', async () => {
    const { wrapper, lines } = await show(PROJECT, [{ ...GOOD, seconds: 60, grams: null }]);
    expect(lines).toEqual(['Good', 'Dec 23, 2026', '1 min', 'See the print']);
    expect(marks(wrapper)).toEqual([false, false]);
  });

  it('gives no number of a print that failed', async () => {
    const { wrapper, lines } = await show(PROJECT, [{ ...PRINT, plate: 1 }]);
    expect(lines).toEqual(['Failed', 'Dec 20, 2026', 'Plate 1', 'See the print']);
    expect(marks(wrapper)).toEqual([false, false]);
  });

  it('is nowhere for another version, or without a print', async () => {
    expect((await show(PROJECT, [{ ...GOOD, version: { file_id: 'plate', number: 2 } }])).card.exists()).toBe(false);
    expect((await show(PROJECT, [])).card.exists()).toBe(false);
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

describe('a print of the journal', () => {
  const own = { ...PRINT, spools: [], photos: [] };
  const object = { file_id: 'plate', number: 1, plate: 2, picture: null };
  const line = (id: string, more = {}) => ({ project_id: 'p1', project: 'Lamp', editable: true, object, print: { ...own, id }, ...more });
  const start = async (routes = {}) => {
    const requests = serve({
      'GET /prints': [line('pr1'), line('pr2', { editable: false })], 'GET /projects/p1': { ...PROJECT, prints: [own] },
      'PUT /projects/p1/prints/pr1': own, 'DELETE /projects/p1/prints/pr1': undefined, ...routes,
    });
    const wrapper = await open(PrintsView, {}, 'used');
    const asked = (route: string) => requests.filter((one) => one.route === route);
    return { wrapper, asked };
  };
  const CHANGE = 'Change: plate.gcode.3mf, v1, Dec 20, 2026';

  it('is corrected there, by those who may', async () => {
    const { wrapper, asked } = await start();
    expect(wrapper.findAll('li').map((one) => one.findAll('button').length)).toEqual([1, 0]);
    expect(asked('GET /projects/p1')).toHaveLength(0);
    await click(CHANGE);
    const before = asked('GET /prints').length;
    expect(dialog().text()).toContain('Change the print');
    await field('Remarks').setValue('Glue helps.');
    await submit();
    expect(asked('PUT /projects/p1/prints/pr1')[0]?.body).toMatchObject({ notes: 'Glue helps.', result: 'failed' });
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(asked('GET /prints')).toHaveLength(before + 1);
  });

  it('shows what was printed, while it is there', async () => {
    const { wrapper } = await start({ 'GET /prints': [line('pr1'), line('pr2', { object: null })] });
    const [first, second] = wrapper.findAll('li').map((one) => one.get('.picture'));
    expect(first?.get('img').attributes('src')).toBe('/api/v1/projects/p1/files/plate/versions/1/picture?plate=2');
    expect(second?.find('img').exists()).toBe(false);
  });

  it('is deleted there, after a question', async () => {
    const { asked } = await start();
    await click(CHANGE);
    const before = asked('GET /prints').length;
    await click('Delete');
    const question = page.findAll('[role="dialog"], [role="alertdialog"]').at(-1);
    await question?.findAll('button').find((one) => one.text() === 'Delete')?.trigger('click');
    await flushPromises();
    expect(asked('DELETE /projects/p1/prints/pr1')).toHaveLength(1);
    expect(asked('GET /prints')).toHaveLength(before + 1);
    expect(page.find('[role="dialog"]').exists()).toBe(false);
  });

  it('opens nothing when it is gone meanwhile', async () => {
    await start({ 'GET /projects/p1': { ...PROJECT, prints: [] } });
    await click(CHANGE);
    expect(page.find('[role="dialog"]').exists()).toBe(false);
  });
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
  const drawn = { file_id: 'plate', number: 1, plate: 2, picture: null };
  const last = (print: Partial<Print>, object: typeof drawn | null = drawn) => ({
    project_id: 'Lamp', project: 'Lamp', editable: true, object, print: { ...PRINT, ...print },
  });
  const routes = {
    'GET /projects': [summary('Lamp', 'active'), summary('Vase', 'done')],
    'GET /recent-files': [{ ...recent('sliced'), cost: { total: 0.89, currency: 'EUR', parts: {}, basis: {}, sale: null } }, recent('mesh')],
    'GET /prints': [last({})],
    'GET /waiting': [],
  };

  it('shows where work goes on', async () => {
    serve(routes);
    const wrapper = await open(HomeView, {}, 'used');
    expect(wrapper.text()).toContain('Lampv1, in progress');
    expect(wrapper.text()).not.toContain('Vase');
    expect(wrapper.text()).toContain('mesh.x, v2');
    const files = wrapper.findAll('section').find((one) => one.get('h2').text() === 'Last files');
    expect(files?.findAll('.muted').map((one) => one.text())).toEqual(['Lamp, Dec 21, 2026, cost €0.89', 'Lamp, Dec 21, 2026']);
    expect(wrapper.text()).toContain('Last prints');
    // They are there to go on with, and ask for nothing.
    expect(files?.findAll('a').map((one) => one.attributes('href'))).toEqual(['/projects/Lamp?file=sliced', '/projects/Lamp?file=mesh']);
    expect(files?.find('button').exists()).toBe(false);
  });

  it('sums each print up in one line, that leads to its file', async () => {
    const used = (name: string, color: string | null) => ({ id: name, source: 'Spoolman', name, material: 'PLA', color, look: null, grams: 5 });
    serve({
      ...routes,
      'GET /prints': [
        last({ plate: 2, spools: [used('Red', '#e72f1d'), used('Unknown', null)] }),
        last({ id: 'pr2', version: null, seconds: null, grams: null }, null),
        last({ id: 'pr3', version: null, file_name: null, number: null, photos: [], seconds: null }, null),
      ],
    });
    const wrapper = await open(HomeView, {}, 'used');
    const section = wrapper.findAll('section').find((one) => one.get('h2').text() === 'Last prints');
    const lines = section?.findAll('li a') ?? [];
    expect(lines.map((one) => [one.get('strong').text(), one.get('.muted').text().replace(/\s+/g, ' ')])).toEqual([
      ['plate.gcode.3mf, v1', 'Failed Dec 20, 2026, Lamp, Plate 2, 2 h 36 min, 41 g'],
      ['plate.gcode.3mf, v1', 'Failed Dec 20, 2026, Lamp'],
      ['Lamp', 'Failed Dec 20, 2026, 41 g'],
    ]);
    // At the top of its project, and not at its line in the middle of the page.
    expect(lines.map((one) => one.attributes('href'))).toEqual(['/projects/Lamp?file=plate', '/projects/Lamp', '/projects/Lamp']);
    // What was printed, or else a photo of it, or else the empty plate.
    expect(lines.map((one) => one.find('img').exists() && one.get('img').attributes('src'))).toEqual([
      '/api/v1/projects/Lamp/files/plate/versions/1/picture?plate=2', '/api/v1/projects/Lamp/photos/ph1/preview', false,
    ]);
    // The colours have names, for those who cannot see them.
    expect(lines[0]?.get('[role="img"]').attributes('aria-label')).toBe('Red, Unknown');
    expect(lines[1]?.find('[role="img"]').exists()).toBe(false);
  });

  it('does not mention prints to those who have none', async () => {
    const requests = serve(routes);
    const wrapper = await open(HomeView, {}, 'off');
    expect(wrapper.text()).not.toContain('Last prints');
    expect(wrapper.findAll('button').map((one) => one.text())).toEqual(['Add files', 'New project']);
    expect(requests.map(({ route }) => route)).not.toContain('GET /prints');
  });

  it('helps to start', async () => {
    serve({ 'GET /projects': [], 'GET /recent-files': [], 'GET /waiting': [] });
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
