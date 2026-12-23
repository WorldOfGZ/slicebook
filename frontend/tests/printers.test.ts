import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Cost, Offer, Printer, PrinterSetup, Project } from '@/api/client';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import HomeView from '@/views/HomeView.vue';
import ProjectView from '@/views/project/ProjectView.vue';
import PrintersPage from '@/views/settings/PrintersPage.vue';

import { agree, fail, open, serve, signedIn } from './server';

vi.mock('@/three/read', () => ({ formatOf: () => undefined }));

const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');
async function click(text: string): Promise<void> {
  const button = page.findAll('button').find((one) => (one.attributes('aria-label') ?? one.text()) === text);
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

const SUMMARY = {
  id: 'p1', title: 'Game', status: 'active', role: 'owner', updated_at: '2026-12-21T18:00:00Z', tags: [],
  files: 1, version: 1, cover: null, object: null,
};
const JOB: Printer['job'] = {
  project_id: 'p1', project: 'Game', version: { file_id: 'f1', number: 1 }, file_name: 'game.3mf',
  plate: 3, sure: false, object: null,
};
const PRINTING: Printer = { id: 'u1', name: 'U1', activity: 'printing', progress: 0.456, left: 7500, job: JOB };
const OFFER: Offer = {
  id: 'o1', project_id: 'p1', project: 'Game', version: { file_id: 'f1', number: 1 }, file_name: 'game.3mf',
  number: 1, plate: 2, sure: false, printer: 'U1', printed_at: '2026-12-21T17:19:00Z', result: 'failed',
  seconds: 5400, grams: 12.5, object: null,
  filament: [{ material: 'PLA', color: '#111111', grams: 12 }, { material: 'PLA', color: '#ffffff', grams: 0.5 }],
};

describe('the home page', () => {
  beforeEach(() => vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] }));
  afterEach(() => vi.useRealTimers());

  /** Every page is mounted by `open`, which has its own session. */
  const start = async (printers: () => Printer[], offers: () => Offer[] = () => [], account = {}) => {
    const requests = serve({
      'GET /projects': [SUMMARY], 'GET /recent-files': [],
      'GET /printers': () => printers(), 'GET /offers': () => offers(),
      'DELETE /offers/o1': undefined,
    });
    const { defineComponent, h, onBeforeMount } = await import('vue');
    const Page = defineComponent({
      setup() {
        onBeforeMount(() => undefined);
        useSession().features = ['printer_source'];
        return () => h(HomeView);
      },
    });
    const wrapper = await open(Page, account, 'unused');
    return { wrapper, asked: (route: string) => requests.filter((one) => one.route === route).length };
  };

  it('shows printers at work, then a quiet line for the others', async () => {
    const idle: Printer = { ...PRINTING, id: 'x', name: 'Sleepy', activity: 'idle', progress: null, left: null, job: null };
    const other: Printer = { ...PRINTING, id: 'y', name: 'Voron', activity: 'paused', left: null, job: null };
    const { wrapper } = await start(() => [PRINTING, idle, { ...idle, id: 'z', activity: 'away' }, other]);
    const lines = wrapper.findAll('ul[aria-label="Printers at work"] > li').map((one) => one.text());
    expect(lines).toHaveLength(2);
    expect(lines[0]).toContain('U1 prints Game');
    expect(lines[0]).toContain('game.3mf, Plate 3');
    expect(lines[0]).toContain('45 %, 2 h 05 min left');
    // What it prints is nobody's business.
    expect(lines[1]).toContain('Voron prints something else');
    expect(lines[1]).toContain('Paused');
    expect(wrapper.findAll('p.waiting span').map((one) => one.text())).toEqual([
      'Sleepy at rest', 'Sleepy is off, or out of reach',
    ]);
    expect(wrapper.get('a.line').attributes('href')).toBe('/projects/p1?file=f1');
  });

  it('looks again, and proposes what ended', async () => {
    let done = false;
    const { wrapper, asked } = await start(() => (done ? [] : [PRINTING]), () => (done ? [OFFER] : []));
    expect(wrapper.text()).not.toContain('To write down?');
    done = true;
    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(asked('GET /printers')).toBe(2);
    expect(wrapper.text()).toContain('Game, Plate 2');
    expect(wrapper.text()).toMatch(/Stopped, U1, .*1 h 30 min, 13 g/);
    expect(wrapper.text()).toContain('Recognised by its name, from game.3mf.');
    await click('Do not write down: Game, Plate 2');
    expect(asked('DELETE /offers/o1')).toBe(1);
    expect(wrapper.text()).not.toContain('To write down?');
    wrapper.unmount();
    await vi.advanceTimersByTimeAsync(30_000);
    expect(asked('GET /printers')).toBe(2);
  });

  it('says nothing when printers cannot be asked, nor to who can only look', async () => {
    const { wrapper } = await start(() => fail(503, 'unavailable') as never);
    expect(wrapper.text()).toContain('Game');
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
    wrapper.unmount();
    const { asked } = await start(() => [PRINTING], () => [], { role: 'viewer' });
    expect(asked('GET /printers')).toBe(0);
  });
});

describe('writing down what a printer proposes', () => {
  const plate = (number: number) => ({
    number, name: '', seconds: 100, grams: 1, layers: null, objects: [], picture: false, filaments: [],
  });
  const version = {
    number: 1, size: 10, sha256: 'x', comment: '', sent_as: null, created_at: '2026-12-21T10:00:00Z', author: null,
    analysis: 'done', shape: null, picture: null, light: [], cost: null, sources: [],
    details: { slicer: null, printer: 'Another', nozzle: null, layer_height: null, personal: [], plates: [plate(1), plate(2)] },
  };
  const project = {
    ...SUMMARY, description: '', cover: null, folder: 'game', created_at: SUMMARY.updated_at, notes: [], photos: [], links: [], prints: [],
    members: [], files: [{ id: 'f1', name: 'game.3mf', role: 'mesh', color: null, cleaned: true, versions: [version] }],
  } as unknown as Project;

  it('starts with what really happened', async () => {
    const requests = serve({
      'GET /projects/p1': project, 'GET /offers': [OFFER], 'GET /prints': [], 'POST /projects/p1/prints': { id: 'new' },
    });
    await router.push('/projects/p1?offer=o1');
    await open(ProjectView, {}, 'unused');
    await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true), { timeout: 4000 });
    await submit();
    expect(requests.find(({ route }) => route === 'POST /projects/p1/prints')?.body).toMatchObject({
      offer: 'o1', result: 'failed', printer: 'U1', plate: 2, seconds: 5400, grams: 12.5,
      printed_at: '2026-12-21T17:19:00.000Z', version: { file_id: 'f1', number: 1 },
    });
    expect(router.currentRoute.value.query.offer).toBeUndefined();
    // The next one has nothing to do with it.
    await click('Write a print down');
    await submit();
    const sent = requests.filter(({ route }) => route === 'POST /projects/p1/prints').at(-1)?.body;
    expect(sent).toMatchObject({ result: 'success', printer: 'Another' });
    expect(sent).not.toHaveProperty('offer');
  });

  it('opens nothing for an offer that is gone', async () => {
    serve({ 'GET /projects/p1': project, 'GET /offers': [] });
    await router.push('/projects/p1?offer=o1');
    await open(ProjectView, {}, 'unused');
    await vi.waitFor(() => expect(router.currentRoute.value.query.offer).toBeUndefined(), { timeout: 4000 });
    expect(page.find('[role="dialog"]').exists()).toBe(false);
  });
});

describe('the settings of printers', () => {
  const fields: PrinterSetup['kinds'][number]['fields'] = [
    { name: 'address', kind: 'url', required: true, value: null, known: false, group: null, suggestion: null, nullable: false },
    { name: 'key', kind: 'secret', required: false, value: null, known: false, group: null, suggestion: null, nullable: false },
  ];
  const texts = { en: { name: 'Klipper', help: 'Only reads.', address: 'Address', address_hint: '', key: 'API key', key_hint: '' } };
  const kinds = [{ id: 'moonraker', fields, texts }];
  const u1 = { id: 'u1', name: 'U1', slicer_name: null, files: 0, costs: null, kind: 'moonraker', fields, looked: true, problem: null };
  /** While costs are off. */
  const plain = { kinds, named: [], costs: null, cost_texts: {} };

  it('adds one, and keeps the window when it does not answer', async () => {
    let list: PrinterSetup['printers'] = [];
    const away = { ...u1, problem: 'not_ready' as const };
    const doing = (activity: string) => [{ id: 'u1', name: 'U1', activity, progress: null, left: null, job: null }];
    const requests = serve({
      'GET /printers/setup': () => ({ ...plain, printers: list }), 'GET /session': signedIn(),
      'GET /printers': () => doing(list[0]?.problem ? 'away' : 'idle'),
      'POST /printers': () => (list = [away])[0], 'PUT /printers/u1': () => (list = [u1])[0],
    });
    const wrapper = await open(PrintersPage);
    expect(wrapper.text()).toContain('Nothing changes without them');
    await click('Add a printer');
    expect(dialog().text()).toContain('Only reads.');
    // A single kind: nobody has to choose it.
    expect(dialog().find('select').exists()).toBe(false);
    await field('Name').setValue('U1');
    await field('Address').setValue('http://u1:7125');
    await submit();
    expect(requests.find(({ route }) => route === 'POST /printers')?.body).toEqual({
      kind: 'moonraker', name: 'U1', settings: { address: 'http://u1:7125', key: '' }, costs: {},
    });
    expect(dialog().text()).toContain('It is saved, but: It answers, but the printer is not ready.');
    await submit();
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(wrapper.text()).toContain('Works');
    expect(wrapper.text()).toContain('At rest. The home page will say how far it is as soon as it prints.');
  });

  it('forgets one, and its key', async () => {
    const [address, key] = fields;
    if (!address || !key) throw new Error('unreachable');
    const known = { ...u1, fields: [address, { ...key, known: true }] };
    const requests = serve({
      'GET /printers/setup': { ...plain, printers: [known] }, 'GET /session': signedIn(),
      'GET /printers': [{ id: 'u1', name: 'U1', activity: 'printing', progress: 0.5, left: null, job: null }],
      'PUT /printers/u1': u1, 'DELETE /printers/u1': undefined,
    });
    const wrapper = await open(PrintersPage);
    expect(wrapper.text()).toContain('Printing now, at the top of the home page.');
    await click('Set up: U1');
    await agree(requests, () => click('Forget what is saved'), 'It is erased at once.', 'Forget what is saved');
    expect(requests.find(({ route }) => route === 'PUT /printers/u1')?.body).toEqual({ name: 'U1', settings: { key: '' }, costs: {} });
    await click('Set up: U1');
    await field('Name').setValue('Workshop');
    await agree(requests, () => click('Forget this printer'), 'Forget U1?', 'Forget this printer');
    expect(requests.some(({ route }) => route === 'DELETE /printers/u1')).toBe(true);
    expect(page.find('[role="dialog"]').exists()).toBe(false);
  });

  describe('with costs', () => {
    const number = (name: string, value: number | null = null) =>
      ({ name, kind: 'number', required: false, value, known: value !== null, group: null, suggestion: null, nullable: true }) as const;
    const cost = (total: number, parts: Record<string, number>, basis: Record<string, number>): Cost =>
      ({ total, currency: 'EUR', parts, basis, sale: null, printer: null, filaments: [] });
    const POWER = { power: 100, electricity_price: 0.25 };
    const usual = cost(0.13, { machine: 0.1, electricity: 0.03 }, { machine_price: 0.1, ...POWER });
    const own = cost(0.23, { machine: 0.2, electricity: 0.03 }, {
      machine_price: 0.2, machine_cost: 1000, machine_hours: 5000, power: 120, electricity_price: 0.25,
    });
    const empty = { fields: ['price', 'upkeep', 'hours', 'power'].map((name) => number(name)), hour: usual, own: false };
    const typed = {
      fields: [number('price', 900), number('upkeep', 100), number('hours', 5000), number('power', 120)], hour: own, own: true,
    };
    const cost_texts = { en: {
      price: 'Purchase price', price_hint: '', upkeep: 'Upkeep', upkeep_hint: '', hours: 'Expected hours', hours_hint: '',
      power: 'Power', power_hint: '',
    } };
    const mini = { ...u1, id: 'm', name: 'Mini', slicer_name: 'Bambu Lab A1 mini', files: 6, costs: typed, kind: null, fields: [], looked: false };
    const linked = { ...u1, files: 1, costs: empty };
    const set = { kinds, printers: [linked, mini], named: [{ name: 'Ender-3 V3', files: 2 }], costs: empty, cost_texts };
    const start = async (setup: unknown = set, routes = {}) => {
      const requests = serve({
        'GET /printers/setup': setup, 'GET /session': signedIn(), 'GET /printers': [], 'POST /printers/hour': own, ...routes,
      });
      const wrapper = await open(PrintersPage);
      return { wrapper, bodies: (route: string) => requests.filter((one) => one.route === route).map(({ body }) => body) };
    };
    const lines = (wrapper: { findAll: (selector: string) => { text: () => string }[] }) =>
      wrapper.findAll('li').map((one) => one.text().replace(/\s+/g, ' '));
    const sums = () => dialog().get('.sums').text().replace(/\s+/g, ' ');
    const choices = (label: string) => {
      const found = dialog().findAll('label').find((one) => one.text() === label);
      return found && dialog().get<HTMLSelectElement>(`#${found.attributes('for')}`);
    };

    it('lists the printers that files name, with the rate of each one', async () => {
      const { wrapper } = await start();
      const [first, second, third] = lines(wrapper);
      expect(first).toMatch(/U1 ?Works ?Named by 1 file\. ?Usual rate, €0\.13 an hour/);
      expect(second).toMatch(/Mini ?Not linked\. Named by 6 files\. ?€0\.23 an hour/);
      expect(third).toMatch(/Ender-3 V3 ?Not linked\. Named by 2 files\. ?Usual rate, €0\.13 an hour/);
      expect(wrapper.text()).toContain('Those that your files name are there too');
    });

    it('says nothing of a rate that is not set', async () => {
      const free = { ...empty, hour: cost(0, {}, {}) };
      const { wrapper } = await start({ ...set, printers: [{ ...mini, costs: { ...free, own: true } }], costs: free });
      expect(lines(wrapper)[0]).toContain('€0.00 an hour');
      expect(lines(wrapper)[1]).not.toContain('an hour');
    });

    it('gives prices to one that files name, without a link', async () => {
      const { bodies } = await start(set, { 'POST /printers': { ...mini, id: 'e' } });
      await click('Set up: Ender-3 V3');
      expect(dialog().text()).toContain('Slicebook does not read it.');
      expect(dialog().findAll('h3').map((one) => one.text())).toEqual(['Link', 'What it costs']);
      expect(choices('Kind')?.element.value).toBe('');
      expect(sums()).toMatch(/Usual rate, 100 W at €0\.25 a kWh ?Wear ?€0\.10 ?Electricity ?€0\.03 ?One hour ?€0\.13/);
      // Its name in files stays, whatever people call it.
      await field('Name').setValue('The old one');
      await field('Purchase price').setValue('900');
      await field('Upkeep').setValue('100');
      await field('Expected hours').setValue('5000');
      await vi.waitFor(() => expect(sums()).toMatch(/€1,000 over 5,000 h, 120 W at €0\.25 a kWh.*One hour ?€0\.23/));
      // Once, after the last field. What is empty is not zero.
      const costs = { price: 900, upkeep: 100, hours: 5000, power: null };
      expect(bodies('POST /printers/hour')).toEqual([{ costs }]);
      await submit();
      expect(bodies('POST /printers')).toEqual([{ name: 'The old one', settings: {}, slicer_name: 'Ender-3 V3', costs }]);
      expect(page.find('[role="dialog"]').exists()).toBe(false);
    });

    it('proposes the names that files give, and links one that was not', async () => {
      const { bodies } = await start(set, { 'PUT /printers/m': { ...mini, kind: 'moonraker', fields, looked: true } });
      await click('Set up: Mini');
      const names = choices('In your files, it is called');
      expect(names?.findAll('option').map((one) => one.text())).toEqual(['As above', 'Bambu Lab A1 mini', 'Ender-3 V3']);
      expect(names?.element.value).toBe('Bambu Lab A1 mini');
      await names?.setValue('');
      await choices('Kind')?.setValue('moonraker');
      expect(dialog().text()).toContain('Only reads.');
      await field('Address').setValue('http://mini:7125');
      await field('Power').setValue('0');
      await submit();
      expect(bodies('PUT /printers/m')).toEqual([{
        name: 'Mini', kind: 'moonraker', settings: { address: 'http://mini:7125', key: '' }, slicer_name: '',
        costs: { price: 900, upkeep: 100, hours: 5000, power: 0 },
      }]);
    });

    it('asks the name in files only when there is one to choose, and the link only once', async () => {
      await start({ ...set, named: [] });
      await click('Set up: U1');
      expect(choices('In your files, it is called')).toBeUndefined();
      expect(choices('Kind')).toBeUndefined();
      expect(field('Purchase price').element.value).toBe('');
    });

    it('tells who may have added it under another name', async () => {
      const { wrapper } = await start({ ...set, printers: [{ ...linked, files: 0 }] });
      await click('Set up: Ender-3 V3');
      expect(dialog().text()).toContain('Did you already add it under another name?');
      wrapper.unmount();
      await start();
      await click('Set up: Ender-3 V3');
      expect(dialog().text()).not.toContain('Did you already add it under another name?');
    });

    it('says what is missing to count electricity, and hides a sum that nobody knows', async () => {
      const answers: unknown[] = [cost(0.1, { machine: 0.1 }, { machine_price: 0.1, power: 80 }), null];
      await start(set, { 'POST /printers/hour': () => answers.shift() });
      await click('Add a printer');
      // The usual thing to add is one to read.
      expect(choices('Kind')?.element.value).toBe('moonraker');
      await field('Power').setValue('80');
      await vi.waitFor(() => expect(sums()).toContain('Electricity does not count yet'));
      expect(sums()).toMatch(/^Usual wear ?Wear ?€0\.10 ?One hour ?€0\.10/);
      await field('Power').setValue('81');
      await vi.waitFor(() => expect(dialog().find('.sums').exists()).toBe(false));
    });
  });
});
