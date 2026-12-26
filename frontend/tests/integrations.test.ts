import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';

import type { Integration, Offer, Plate, Print, Project, Spool } from '@/api/client';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import { announced, blank, type Row, total, traced, written } from '@/views/project/filament';
import PrintDialog from '@/views/project/PrintDialog.vue';
import IntegrationsPage from '@/views/settings/IntegrationsPage.vue';

import { agree, fail, open, serve, signedIn } from './server';

const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');
/** The spool of a row, as it reads. */
const spoolOf = (at: number) => dialog().findAll('fieldset .row button')[at];
const listed = () => page.findAll('[role="option"]');
async function pick(at: number, name: string): Promise<void> {
  await spoolOf(at)?.trigger('click');
  await flushPromises();
  await listed().find((one) => one.text().startsWith(name))?.trigger('click');
  await flushPromises();
}

async function click(text: string): Promise<void> {
  const button = page.findAll('button').find((one) => (one.attributes('aria-label') ?? one.text()) === text);
  if (!button) throw new Error(`no button "${text}"`);
  await button.trigger('click');
  await flushPromises();
}
const submit = async () => {
  await dialog().get('form').trigger('submit');
  await flushPromises();
};
const field = (label: string) => {
  const found = dialog().findAll('label').find((one) => one.text() === label);
  return dialog().get<HTMLInputElement>(`#${found?.attributes('for')}`);
};

const SPOOLMAN: Integration = {
  id: 'spoolman', capabilities: ['filament_source'], outgoing: true, enabled: false, state: null,
  fields: [
    { name: 'address', kind: 'url', required: true, value: null, known: false, group: null, suggestion: null, nullable: false },
    { name: 'password', kind: 'secret', required: false, value: null, known: false, group: null, suggestion: null, nullable: false },
  ],
  suggestions: {},
  texts: { en: { name: 'Spoolman', summary: 'Your spools', help: 'It sends the weight.', address: 'Address', address_hint: 'Like http://nas', password: 'Password', password_hint: 'Encrypted' } },
};
const COST: Integration = {
  id: 'cost', capabilities: ['cost_provider'], outgoing: false, enabled: false, state: null,
  fields: [
    { name: 'power', kind: 'number', required: false, value: 100, known: true, group: 'costs', suggestion: null, nullable: false },
    { name: 'failures', kind: 'number', required: false, value: 0, known: true, group: 'costs', suggestion: 'failed_prints', nullable: false },
    { name: 'margin', kind: 'number', required: false, value: 0, known: true, group: 'sale', suggestion: null, nullable: false },
  ],
  suggestions: {},
  // Only in the reference language: it is still shown.
  texts: {
    en: {
      name: 'Cost', summary: 'What a print costs', help: 'Worked out here.', power: 'Power', power_hint: 'In watts',
      failures: 'Failed prints', margin: 'Margin', group_costs: 'Costs', group_sale: 'Sale',
    },
  },
};
const at = '2026-12-22T10:00:00Z';

describe('integrations', () => {
  const start = async (routes: Record<string, unknown>, ...list: Integration[]) => {
    const session = { ...signedIn(), journal: 'unused' };
    const requests = serve({ 'GET /integrations': list, 'GET /session': session, ...routes });
    await open(IntegrationsPage, {}, 'unused');
    return { requests, sent: (route: string) => requests.filter((one) => one.route === route).map(({ body }) => body) };
  };
  const flip = async (index = 0) => {
    await page.findAll('[role="switch"]')[index]?.trigger('click');
    await flushPromises();
  };

  it('asks for what is needed before it switches one on', async () => {
    const on = { ...SPOOLMAN, enabled: true, state: { problem: null, at } };
    const spools = [spool('1', 'PETG', '#f0b010'), spool('2', 'PLA', '#111111')];
    const { sent } = await start({ 'PUT /integrations/spoolman': on, 'GET /spools': spools }, COST, SPOOLMAN);
    expect(page.text()).toContain('What a print costs');
    await flip(1);
    expect(sent('PUT /integrations/spoolman')).toHaveLength(0);
    expect(dialog().text()).toContain('It sends the weight.');
    await field('Address').setValue(' http://nas:7912 ');
    await submit();
    expect(sent('PUT /integrations/spoolman')).toEqual([
      { enabled: true, settings: { address: 'http://nas:7912', password: '' } },
    ]);
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(page.text()).toContain('Works');
    expect(page.text()).toContain('2 spools found. Pick them when you write a print down');
  });

  it('says why one does not work, and stays open to correct it', async () => {
    const broken: Integration = { ...SPOOLMAN, enabled: true, state: { problem: 'unreachable', at } };
    const { sent } = await start(
      { 'PUT /integrations/spoolman': broken, 'POST /integrations/spoolman/check': { ...broken, state: { problem: null, at } }, 'GET /spools': fail(503, 'integration_failed') },
      SPOOLMAN,
    );
    await flip();
    await field('Address').setValue('http://localhost:7912');
    await submit();
    expect(dialog().text()).toContain('It is saved, but: Nothing answers at this address');
    await click('Close');
    await click('Try again');
    expect(sent('POST /integrations/spoolman/check')).toHaveLength(1);
    expect(page.text()).toContain('Works');
    // They could not be read all the same: nothing is said of them.
    expect(page.text()).not.toContain('found');
  });

  it('says where costs are seen, with an example', async () => {
    const on = { ...COST, enabled: true };
    const file = { project_id: 'p1', project: 'Lamp', file_id: 'f1', name: 'plate.gcode', cost: null };
    const files = [file, { ...file, file_id: 'f2', name: 'arm.gcode', cost: { total: 0.89, currency: 'EUR', parts: {}, basis: {}, sale: null } }];
    await start({ 'PUT /integrations/cost': on, 'GET /recent-files': files }, COST);
    expect(page.text()).not.toContain('details of a sliced file');
    await flip();
    expect(page.text()).toContain('Shown in the details of a sliced file');
    const link = page.get('a[href="/projects/p1?file=f2"]');
    expect(link.text()).toBe('For example, arm.gcode: cost €0.89');
  });

  it('puts costs and the sale apart, and tries the prices on a file while they are typed', async () => {
    const basis = { seconds: 8280, grams: 38 };
    const tried = (cost: number, price: number) => ({
      project_id: 'p1', project: 'Lamp', file_id: 'f2', name: 'arm.gcode', version: 1, created_at: at, object: null, comment: '',
      cost: { total: cost, currency: 'EUR', parts: {}, basis, printer: 'U1', sale: { price, before_tax: price, margin: 1, tax: 0 } },
    });
    let answer: unknown = tried(1.5, 2.5);
    const { sent } = await start({
      'PUT /integrations/cost': { ...COST, enabled: true },
      'POST /integrations/cost/example': () => answer,
      'GET /recent-files': [tried(1.5, 2.5)],
    }, { ...COST, enabled: true, suggestions: { failed_prints: { value: 8.3, count: 12 } } });
    expect(page.text()).toContain('For example, arm.gcode: cost €1.50, selling price €2.50');
    await click('Set up: Cost');
    const groups = () => dialog().findAll('[role="group"]');
    expect(groups().map((one) => one.attributes('aria-label'))).toEqual(['Costs', 'Sale']);
    expect(groups()[0]?.findAll('label').map((one) => one.text())).toEqual(['Power', 'Failed prints']);
    const example = () => dialog().find('.sums');
    await vi.waitFor(() => expect(example().exists()).toBe(true));
    expect(example().text()).toContain('For example, arm.gcode: 38 g, 2 h 18 min, rate of U1');
    expect(example().text()).toMatch(/Total cost\s*€1\.50\s*Selling price\s*€2\.50/);

    // The share is proposed, and typed only when one asks for it.
    expect(dialog().text()).toContain('From the 12 prints written down: 8.3%.');
    expect(field('Failed prints').element.value).toBe('0');
    await click('Use it');
    expect(field('Failed prints').element.value).toBe('8.3');
    expect(dialog().text()).not.toContain('Use it');

    // Two changes in a row are one question, and what cannot be worked out shows nothing.
    const before = sent('POST /integrations/cost/example').length;
    answer = fail(422, 'invalid_settings');
    await field('Margin').setValue('4');
    await field('Margin').setValue('400');
    await vi.waitFor(() => expect(example().exists()).toBe(false));
    expect(sent('POST /integrations/cost/example').slice(before)).toEqual([
      { settings: { power: 100, failures: 8.3, margin: 400 } },
    ]);
  });

  it('shows no example in the window of something else, nor an answer that comes too late', async () => {
    const cost = { total: 1.5, currency: 'EUR', parts: {}, basis: {}, sale: null };
    let answer: (found: unknown) => void = () => undefined;
    const { sent } = await start(
      { 'POST /integrations/cost/example': () => new Promise((resolve) => (answer = resolve)), 'GET /recent-files': [] },
      { ...COST, enabled: true }, SPOOLMAN,
    );
    await click('Set up: Cost');
    await vi.waitFor(() => expect(sent('POST /integrations/cost/example')).toHaveLength(1));
    await click('Close');
    await click('Set up: Spoolman');
    answer({ project_id: 'p1', project: 'Lamp', file_id: 'f2', name: 'arm.gcode', cost });
    await flushPromises();
    expect(dialog().text()).toContain('It sends the weight.');
    expect(dialog().find('.sums').exists()).toBe(false);
  });

  describe('with a price for each material', () => {
    const PRICED: Integration = {
      ...COST,
      enabled: true,
      fields: [
        ...COST.fields,
        { name: 'materials', kind: 'materials', required: false, value: { PETG: 22, WOOD: 30 }, known: true, group: null, suggestion: null, nullable: false },
      ],
      texts: { en: { ...COST.texts.en, materials: 'By material' } },
    };
    const none = { spools: 0, unpriced: 0, lowest: null, highest: null, zero: [] };
    const PLA = { name: 'PLA', files: 5, spools: 29, unpriced: 2, lowest: 13.11, highest: 14.95, zero: ['Burgundy', 'Red', 'Blue', 'Jade', 'Grey'] };
    const example = {
      project_id: 'p1', project: 'Lamp', file_id: 'f2', name: 'arm.gcode', version: 1, created_at: at, object: null, comment: '',
      cost: { total: 1.5, currency: 'EUR', parts: {}, basis: {}, sale: null, filaments: [] },
    };
    const materials = () => dialog().find('[aria-label="By material"]');
    const texts = () => materials().findAll('.known, .field').map((one) => one.text().replace(/\s+/g, ' '));
    const show = async (list: unknown, more: Record<string, unknown> = {}, ...others: Integration[]) => {
      const requests = await start({
        'GET /materials': list, 'GET /recent-files': [], 'POST /integrations/cost/example': example, 'PUT /integrations/cost': PRICED, ...more,
      }, PRICED, ...others);
      await click('Set up: Cost');
      return requests;
    };

    it('asks for the price of those that no spool knows', async () => {
      const { sent } = await show([PLA, { ...none, name: 'PETG', files: 2 }, { ...none, name: 'TPU', files: 1, spools: 1, unpriced: 1 }], {}, { ...SPOOLMAN, enabled: true });
      await vi.waitFor(() => expect(texts()[0]).toContain('€13.11 to €14.95'));
      expect(texts()).toEqual([
        'PLA €13.11 to €14.95 29 spools in Spoolman. Each file takes the one of its colour. 2 spools have no price. '
          + 'Priced at zero in Spoolman: Burgundy, Red, Blue, +2. The price of the filament counts instead.',
        'PETG In 2 of your files.',
        'TPU In 1 of your files. Its spool has no price in Spoolman. Empty: the usual price.',
        // It has a price, and no file uses it any more.
        'WOOD In none of your files.',
      ].map((text) => expect.stringMatching(text.replace(/[\\^$.*+?()[\]{}|]/g, '\\$&').replace(/ /g, ' ?'))));
      expect(field('PETG').element.value).toBe('22');
      await field('TPU').setValue('27,5');
      expect(texts()[2]).not.toContain('Empty');
      await field('WOOD').setValue(' ');
      const settings = { power: 100, failures: 0, margin: 0, materials: { PETG: 22, TPU: 27.5, WOOD: null } };
      await vi.waitFor(() => expect(sent('POST /integrations/cost/example').at(-1)).toEqual({ settings }));
      await submit();
      expect(sent('PUT /integrations/cost')).toEqual([{ enabled: true, settings }]);
    });

    it('does without a currency, or the name of who knows the spools', async () => {
      const one = { ...PLA, spools: 1, unpriced: 0, lowest: 14.95, zero: [] };
      await show([one], { 'POST /integrations/cost/example': null });
      expect(texts()[0]).toMatch(/^PLA ?14\.95 ?1 spool in your filament manager\. Each file takes the one of its colour\.$/);
    });

    it('leaves them out when they cannot be read, or when there is none', async () => {
      await show(fail(503, 'unavailable'));
      expect(materials().exists()).toBe(false);
      expect(field('Power').element.value).toBe('100');
      await field('Power').setValue('90');
      await submit();
      expect(page.find('[role="dialog"]').exists()).toBe(false);
    });
  });

  it('says what is missing when no file has a cost', async () => {
    await start({ 'GET /recent-files': [] }, { ...COST, enabled: true });
    expect(page.text()).toContain('None of your files says its time and its weight yet.');
  });

  it('switches one off at once, and tells when it cannot', async () => {
    const { sent } = await start({ 'PUT /integrations/cost': fail(503, 'unavailable') }, { ...COST, enabled: true });
    await flip();
    expect(sent('PUT /integrations/cost')).toEqual([{ enabled: false, settings: {} }]);
    expect(page.text()).toContain('database');
  });

  it('reads numbers as people write them', async () => {
    const { sent } = await start({ 'PUT /integrations/cost': COST }, COST);
    await click('Set up: Cost');
    expect(field('Power').element.value).toBe('100');
    await field('Power').setValue('0,25');
    await submit();
    expect(sent('PUT /integrations/cost')).toEqual([{ enabled: false, settings: { power: 0.25, failures: 0, margin: 0 } }]);
  });

  it('keeps a password that is not typed again, and forgets it when asked', async () => {
    const [address, password] = SPOOLMAN.fields;
    if (!address || !password) throw new Error('unreachable');
    const known: Integration = {
      ...SPOOLMAN, enabled: true, state: { problem: null, at },
      fields: [{ ...address, value: 'http://nas', known: true }, { ...password, known: true }],
    };
    const { requests, sent } = await start({ 'PUT /integrations/spoolman': known }, known);
    await click('Set up: Spoolman');
    expect(field('Password').attributes('placeholder')).toBe('Saved');
    await agree(requests, () => click('Forget what is saved'), 'It is erased at once.', 'Forget what is saved');
    await submit();
    expect(sent('PUT /integrations/spoolman')).toEqual([
      { enabled: true, settings: { password: '' } },
      { enabled: true, settings: { address: 'http://nas' } },
    ]);
  });
});

const spool = (id: string, material: string, color: string | null, left: number | null = 500): Spool => ({
  id, number: id, name: `Spool ${id}`, material, color, look: null, left, location: null, brand: null, full: 1000, price_per_kg: null, used_at: null, page: null, source: null, zero_price: false,
});
const plate = (...filaments: Plate['filaments']): Plate => ({
  number: 1, name: '', seconds: 3600, grams: 50, layers: null, objects: [], picture: false, pieces: [], filaments,
});
const filament = (type: string, color: string, grams: number) => ({ type, color, grams, metres: null });

describe('filament', () => {
  it('has a line for each filament of the plates', () => {
    const plates = [plate(filament('PLA', '#111111', 10.1), filament('PETG', '#f0b010', 5)), plate(filament('PLA', '#111111', 0.2))];
    expect(announced(plates).map(({ material, grams }) => [material, grams])).toEqual([['PLA', '10.3'], ['PETG', '5']]);
    expect(announced([plate()])).toEqual([blank('50')]);
    expect(announced([])).toEqual([blank()]);
    expect(total(announced(plates))).toBe(15.3);
  });

  const row = (color: string | null, more: Partial<Row> = {}): Row => ({ material: 'PLA', color, grams: '5', spool: '', ...more });
  /** The spool of each filament, and how it was found: `7 printer`, or `? 3 1` when there is a doubt. */
  const trace = (rows: Row[], spools: Spool[], job?: { at: Date; seconds: number }) =>
    traced(rows, spools, job).map(({ spool: id, clue, likely }) => (id ? `${id} ${clue}` : ['?', ...(likely ?? [])].join(' ')));

  it('comes from a spool only when there is no doubt', () => {
    const spools = [spool('1', 'petg', '#f2b71c'), spool('2', 'PETG', '#2f6f8f'), spool('3', 'PLA', '#f0b010'), spool('4', 'PETG', null)];
    const orange = row('#f0b010', { material: 'PETG' });
    expect(trace([orange], spools)).toEqual(['1 color']);
    // The very same colour wins over one that looks like it. Two of them are a doubt.
    expect(trace([orange], [...spools, spool('5', 'PETG', '#f0b010')])).toEqual(['5 color']);
    expect(trace([orange], [...spools, spool('5', 'PETG', '#eeb830')])).toEqual(['? 1 5']);
    expect(trace([row('#f0b010', { material: 'PETG', spool: '9' })], spools)).toEqual(['9 undefined']);
    for (const other of [row(null), row('#00ff00'), row('#f0b010', { material: null }), row('#f0b010', { material: 'ABS' })]) {
      expect(trace([other], spools)).toEqual(['?']);
    }
  });

  const AT = new Date('2026-12-21T17:00:00Z');
  const JOB = { at: AT, seconds: 3600 };
  const used = (one: Spool, minutes: number): Spool => ({ ...one, used_at: new Date(AT.getTime() + minutes * 60_000).toISOString() });
  /** Whites that nobody can tell from the white of a slicer, and two spools of the same red. */
  const [CREAM, PALE, RED, SPARE, BROWN] = [
    spool('1', 'PLA', '#f5f0dc'), spool('2', 'PLA', '#dfe3e6'), { ...spool('3', 'PLA', '#e03020'), name: 'Red' },
    { ...spool('4', 'PLA', '#e03020'), name: 'Red' }, spool('5', 'PLA', '#cb8748'),
  ];

  it('is found among those that look the same by the one that was used', () => {
    const file = [row('#ffffff'), row('#ff0000')];
    const all = [CREAM, PALE, RED, SPARE, BROWN];
    expect(trace(file, all, JOB)).toEqual(['? 2 1', '? 3 4']);
    const after = [CREAM, used(PALE, 7), used(RED, 7), SPARE, BROWN];
    expect(trace(file, after, JOB)).toEqual(['2 use', '3 use']);
    // Without a printer that says when it ended, only the red that was opened is known.
    expect(trace(file, after)).toEqual(['? 2 1', '3 color']);
    // A colour that ended early, another print long after, and both whites at once.
    expect(trace([row('#ffffff')], [CREAM, used(PALE, -59)], JOB)).toEqual(['2 use']);
    expect(trace([row('#ffffff')], [CREAM, used(PALE, 31)], JOB)).toEqual(['? 2 1']);
    expect(trace([row('#ffffff')], [CREAM, used(PALE, -61)], JOB)).toEqual(['? 2 1']);
    expect(trace([row('#ffffff')], [used(CREAM, 1), used(PALE, 1), RED], JOB)).toEqual(['? 2 1']);
  });

  it('is a doubt when another one was used than those of its colour', () => {
    // The default red of a slicer, printed in brown.
    expect(trace([row('#ff0000')], [RED, used(BROWN, 5)], JOB)).toEqual(['? 5 3']);
    expect(trace([row('#00ff00')], [RED, used(BROWN, 5)], JOB)).toEqual(['? 5']);
    // It is the one of another filament of the same print, or of another material.
    expect(trace([row('#ff0000'), row('#cb8748')], [RED, used(BROWN, 5)], JOB)).toEqual(['3 color', '5 color']);
    expect(trace([row('#ff0000')], [RED, used({ ...BROWN, material: 'PETG' }, 5)], JOB)).toEqual(['3 color']);
  });

  it('is first of all what was in the printer', () => {
    const loaded = (color: string, brand: string | null = 'Acme') => row(color, { loaded: true, brand });
    const [acme, other] = [{ ...BROWN, brand: 'ACME' }, { ...BROWN, id: '6', brand: 'Other' }];
    expect(trace([loaded('#cb8748')], [other, acme])).toEqual(['5 printer']);
    expect(trace([loaded('#cb8748')], [other, BROWN])).toEqual(['5 printer']);
    // Whatever else was used in the meantime.
    expect(trace([loaded('#cb8748')], [acme, used(RED, 1)], JOB)).toEqual(['5 printer']);
    expect(trace([loaded('#e03020')], [RED, used(SPARE, 1)], JOB)).toEqual(['4 printer']);
    // Another brand is only likely, and nothing is known of a brand that nobody typed.
    expect(trace([loaded('#cb8748')], [other])).toEqual(['? 6']);
    expect(trace([loaded('#cb8748', null)], [other])).toEqual(['6 printer']);
    expect(trace([loaded('#00ff00')], [other, used(RED, 1)], JOB)).toEqual(['?']);
  });

  it('is read again from a print, with what no spool gave', () => {
    const used = { id: '1', source: 'Spoolman', name: 'Orange', material: 'PETG', color: '#f0b010', look: null, grams: 30 };
    const print = { grams: 40.5, spools: [used, { ...used, id: '', grams: 4 }] } as Print;
    expect(written(print).map(({ spool: id, grams }) => [id, grams])).toEqual([['1', '30'], ['', '6.5']]);
    expect(written({ grams: null, spools: [] } as unknown as Print)).toEqual([blank()]);
  });
});

describe('a print and its spools', () => {
  const details = { slicer: null, printer: 'U1', nozzle: null, layer_height: null, bed: [], personal: [], plates: [plate(filament('PETG', '#f0b010', 41.2))] };
  const version = { number: 1, details, sources: [] };
  const project = { id: 'p1', prints: [], files: [{ id: 'f1', name: 'plate.gcode', role: 'sliced', versions: [version] }] } as unknown as Project;
  const write = async (routes: Record<string, unknown>, print?: Print, offer?: Offer) => {
    const requests = serve({ 'GET /prints': [], 'POST /projects/p1/prints': { id: 'new' }, 'PUT /projects/p1/prints/old': { id: 'old' }, ...routes });
    await router.push('/projects/p1');
    const chosen = { file: project.files[0], version: project.files[0]?.versions[0] };
    // The page gives the dialog what it needs, and the session says what is switched on.
    const { defineComponent, h, onBeforeMount } = await import('vue');
    await open(
      defineComponent({
        setup() {
          onBeforeMount(() => (useSession().features = ['filament_source']));
          return () => h(PrintDialog, { project, chosen, print, offer, open: true } as never);
        },
      }),
    );
    await flushPromises();
    return () => requests.find(({ route }) => /^(POST|PUT)/.test(route))?.body as { grams: number; spools?: unknown };
  };

  it('takes the obvious spool, and says when little is left', async () => {
    const sent = await write({ 'GET /spools': [spool('1', 'PETG', '#f0b010', 30), spool('2', 'PLA', '#111111')] });
    expect(dialog().text()).toContain('Only 30 g is left on this spool.');
    expect(spoolOf(0)?.text()).toBe('Spool 1PETG, 30 g left');
    await click('Add a spool');
    expect(dialog().findAll('fieldset .row')).toHaveLength(2);
    await pick(1, 'Spool 2');
    await dialog().findAll('fieldset input[type="number"]')[1]?.setValue('3');
    await submit();
    expect(sent()).toMatchObject({ grams: 44.2, spools: [{ id: '1', grams: 41.2 }, { id: '2', grams: 3 }] });
  });

  it('says where each spool comes from, and shows the likeliest first', async () => {
    const at = '2026-12-21T17:00:00Z';
    const offer = {
      id: 'o1', project_id: 'p1', plate: null, printer: 'U1', printed_at: at, result: 'success', seconds: 3600, grams: 50,
      filament: [
        { material: 'PETG', color: '#cb8748', grams: 30, brand: 'Acme', loaded: true },
        { material: 'PLA', color: '#ffffff', grams: 15, brand: null, loaded: false },
        { material: 'PETG', color: '#2f6f8f', grams: 5, brand: 'Acme', loaded: true },
        { material: 'PLA', color: '#ff0000', grams: 5, brand: null, loaded: false },
      ],
    } as Offer;
    const spools = [
      spool('1', 'PLA', '#dfe3e6'), spool('2', 'PLA', '#f5f0dc'), spool('3', 'PLA', '#e03020', 0),
      // Used by this print: what is left is what it did not take.
      { ...spool('4', 'PETG', '#cb8748', 10), used_at: at },
    ];
    const sent = await write({ 'GET /spools': spools }, undefined, offer);
    const told = () => dialog().findAll('fieldset .row').map((one) => one.findAll('p').map((line) => line.text()).join(' '));
    expect(told()).toEqual([
      'From what was in the printer.',
      'The file wants PLA. The likeliest spools come first in the list.',
      'In the printer: PETG.',
      'From the colour in the file. Only 0 g is left on this spool.',
    ]);
    const groups = async (at: number) => {
      await spoolOf(at)?.trigger('click');
      await flushPromises();
      const names = listed().map((one) => one.get('.name').text());
      const titles = page.findAll('[role="group"]').map((one) => [one.get('p').text(), one.findAll('[role="option"]').length]);
      await spoolOf(at)?.trigger('click');
      await flushPromises();
      return { names, titles };
    };
    expect(await groups(1)).toEqual({
      names: ['No spool', 'Spool 1', 'Spool 2', 'Spool 3', 'Spool 4'],
      titles: [['Most likely', 2], ['Others', 2]],
    });
    // Found, or without any clue: a plain list.
    expect((await groups(0)).titles).toEqual([]);
    expect((await groups(2)).titles).toEqual([]);
    // Someone knows better: it does not come from the printer any more.
    await pick(0, 'Spool 2');
    expect(told()[0]).toBe('');
    await submit();
    expect(sent()).toMatchObject({ offer: 'o1', spools: [{ id: '2', grams: 30 }, { id: '3', grams: 5 }] });
  });

  it('finds a spool by its colour, its brand or its place, and says which are too light', async () => {
    const more = { brand: 'Acmé', location: 'Étagère 2' };
    const spools = [
      { ...spool('1', 'PETG', '#f0b010'), name: 'Sunrise', ...more },
      { ...spool('2', 'PETG', null), name: 'Duo', look: { colors: ['#b3202c', '#1d1f21'], side_by_side: true, finishes: [] } },
      ...['3', '4', '5', '6', '7'].map((id) => spool(id, 'PLA', '#2f6f8f', 20)),
    ];
    await write({ 'GET /spools': spools });
    await spoolOf(0)?.trigger('click');
    await flushPromises();
    const search = page.get<HTMLInputElement>('input[aria-label="Find a spool"]');
    const find = async (typed: string) => {
      await search.setValue(typed);
      await flushPromises();
      return listed().map((one) => one.get('.name').text());
    };
    expect(await find('yellow')).toEqual(['Sunrise']);
    expect(await find('ETAGERE  acme')).toEqual(['Sunrise']);
    expect(await find('black petg')).toEqual(['Duo']);
    expect(await find('purple')).toEqual([]);
    expect(page.text()).toContain('No spool matches.');
    expect(await find('blue')).toHaveLength(5);
    expect(listed()[0]?.text()).toContain('Not enough');
    // The first one that is found is one key away.
    await find('duo');
    await search.trigger('keydown', { key: 'Enter' });
    await flushPromises();
    expect(spoolOf(0)?.text()).toBe('DuoPETG, 500 g left');
    expect(listed()).toHaveLength(0);
  });

  it('is written down without them when they do not answer', async () => {
    const sent = await write({ 'GET /spools': fail(503, 'integration_failed') });
    expect(dialog().text()).toContain('The spools do not answer.');
    await submit();
    expect(sent()).toMatchObject({ grams: 41.2 });
    // Not a word: on a print that has some, they stay.
    expect(sent()).not.toHaveProperty('spools');
  });

  it('keeps a spool that is not at hand any more', async () => {
    const used = { id: '9', source: 'Spoolman', name: 'Gone', material: 'PLA', color: null, grams: 12 };
    const old = { id: 'old', printed_at: at, result: 'success', cause: null, notes: '', printer: '', plate: null, seconds: null, grams: 12, spools: [used], version: null, file_name: null, number: null, failed_pieces: [], lost: null } as unknown as Print;
    const sent = await write({ 'GET /spools': [spool('1', 'PLA', '#111111')] }, old);
    expect(spoolOf(0)?.text()).toBe('Gone, no longer in Spoolman');
    // After another choice, it can still be taken back.
    await pick(0, 'Spool 1');
    expect(spoolOf(0)?.text()).toContain('Spool 1');
    await pick(0, 'Gone');
    await submit();
    expect(sent()).toMatchObject({ spools: [{ id: '9', grams: 12 }] });
  });
});
