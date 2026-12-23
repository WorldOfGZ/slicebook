import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Offer, Printer, PrinterSetup, Project } from '@/api/client';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import HomeView from '@/views/HomeView.vue';
import ProjectView from '@/views/project/ProjectView.vue';
import PrintersPage from '@/views/settings/PrintersPage.vue';

import { fail, open, serve, signedIn } from './server';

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
    { name: 'address', kind: 'url', required: true, value: null, known: false, group: null, suggestion: null },
    { name: 'key', kind: 'secret', required: false, value: null, known: false, group: null, suggestion: null },
  ];
  const texts = { en: { name: 'Klipper', help: 'Only reads.', address: 'Address', address_hint: '', key: 'API key', key_hint: '' } };
  const kinds = [{ id: 'moonraker', fields, texts }];
  const u1 = { id: 'u1', name: 'U1', kind: 'moonraker', fields, looked: true, problem: null };

  it('adds one, and keeps the window when it does not answer', async () => {
    let list: PrinterSetup['printers'] = [];
    const away = { ...u1, problem: 'not_ready' as const };
    const doing = (activity: string) => [{ id: 'u1', name: 'U1', activity, progress: null, left: null, job: null }];
    const requests = serve({
      'GET /printers/setup': () => ({ kinds, printers: list }), 'GET /session': signedIn(),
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
      kind: 'moonraker', name: 'U1', settings: { address: 'http://u1:7125', key: '' },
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
      'GET /printers/setup': { kinds, printers: [known] }, 'GET /session': signedIn(),
      'GET /printers': [{ id: 'u1', name: 'U1', activity: 'printing', progress: 0.5, left: null, job: null }],
      'PUT /printers/u1': u1, 'DELETE /printers/u1': undefined,
    });
    const wrapper = await open(PrintersPage);
    expect(wrapper.text()).toContain('Printing now, at the top of the home page.');
    await click('Set up: U1');
    await click('Forget what is saved');
    expect(requests.find(({ route }) => route === 'PUT /printers/u1')?.body).toEqual({ name: 'U1', settings: { key: '' } });
    await click('Set up: U1');
    await click('Forget this printer');
    expect(requests.some(({ route }) => route === 'DELETE /printers/u1')).toBe(true);
    expect(page.find('[role="dialog"]').exists()).toBe(false);
  });
});
