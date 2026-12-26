import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Cost, FittingFile, Offer, Printer, PrinterMemory, PrinterSetup, Project, RememberedJob } from '@/api/client';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import HomeView from '@/views/HomeView.vue';
import ProjectView from '@/views/project/ProjectView.vue';
import PrintersPage from '@/views/settings/PrintersPage.vue';

import en from '@/locales/en.json';

import { agree, EMPTY, fail, NOBODY, open, serve, signedIn, TAKEN } from './server';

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
  plate: 3, sure: false, clue: 'name', object: null,
};
const PRINTING: Printer = {
  id: 'u1', name: 'U1', activity: 'printing', progress: 0.456, left: 7500, job: JOB, unknown: false, file: null,
};
const UNKNOWN: Printer = { ...PRINTING, job: null, unknown: true };
/** A project with a sliced file of two plates, after a mesh. */
const plate = (number: number) => ({
  number, name: '', seconds: 100, grams: 1, layers: null, objects: [], picture: false, pieces: [], filaments: [],
});
const version = {
  number: 1, size: 10, sha256: 'x', comment: '', sent_as: null, created_at: '2026-12-21T10:00:00Z', author: null,
  analysis: 'done', shape: null, picture: null, light: [], cost: null, sources: [],
  details: { slicer: null, printer: 'Another', nozzle: null, layer_height: null, bed: [], personal: [], plates: [plate(1), plate(2)] },
};
const PROJECT = {
  ...SUMMARY, description: '', cover: null, folder: 'game', ...NOBODY, size: TAKEN, created_at: SUMMARY.updated_at, notes: [], photos: [], links: [], hardware: [], complete: EMPTY, made: null, planned: [], prints: [],
  members: [], files: [{ id: 'f1', name: 'game.3mf', role: 'mesh', color: null, cleaned: true, versions: [version] }],
} as unknown as Project;
const OFFER: Offer = {
  id: 'o1', project_id: 'p1', project: 'Game', version: { file_id: 'f1', number: 1 }, file_name: 'game.3mf',
  number: 1, plate: 2, sure: false, clue: 'name', printer: 'U1', printed_at: '2026-12-21T17:19:00Z', dated: true, result: 'failed',
  seconds: 5400, grams: 12.5, object: null, stopped: [], plates: 2, pieces: null,
  filament: [
    { material: 'PLA', color: '#111111', grams: 12, loaded: false }, { material: 'PLA', color: '#ffffff', grams: 0.5, loaded: false },
  ],
};

describe('the home page', () => {
  beforeEach(() => vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] }));
  afterEach(() => vi.useRealTimers());

  /** Every page is mounted by `open`, which has its own session. */
  const start = async (printers: () => Printer[], offers: () => Offer[] = () => [], account = {}, routes = {}) => {
    const requests = serve({
      'GET /projects': [SUMMARY], 'GET /recent-files': [], 'GET /waiting': [],
      'GET /printers': () => printers(), 'GET /offers': () => offers(),
      'DELETE /offers/o1': undefined, ...routes,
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
    const bodies = (route: string) => requests.filter((one) => one.route === route).map(({ body }) => body);
    return { wrapper, bodies, asked: (route: string) => bodies(route).length };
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
    // It comes from a project that this account does not see: nobody asks where from.
    expect(lines[1]).not.toContain('Choose its project');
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

  it('says what a print was recognised by', async () => {
    const { wrapper } = await start(() => [], () => [{ ...OFFER, clue: 'picture' }]);
    expect(wrapper.text()).toContain('Recognised by the picture of its plate, from game.3mf.');
    wrapper.unmount();
    const certain = await start(() => [], () => [{ ...OFFER, sure: true, clue: null }]);
    expect(certain.wrapper.text()).not.toContain('Recognised');
  });

  describe('with several prints of a file', () => {
    const FILAMENT = [{ material: 'PLA', color: '#111111', grams: 200, loaded: true }];
    const ended = (id: string, printed_at: string, more: Partial<Offer> = {}): Offer => ({
      ...OFFER, id, printed_at, result: 'success', sure: true, clue: null, plate: null, plates: 1, seconds: 3600, grams: 200, filament: FILAMENT, ...more,
    });
    const THREE = [ended('o3', '2026-12-23T10:00:00Z'), ended('o2', '2026-12-22T10:00:00Z'), ended('o1', '2026-12-19T10:00:00Z')];
    const lines = (wrapper: { findAll: (selector: string) => { text: () => string }[] }) =>
      wrapper.findAll('section ul > li .text').map((one) => one.text()).filter((text) => text.startsWith('Game'));
    const WRITE = { 'POST /projects/p1/prints': { id: 'new' }, 'GET /prints': [], 'DELETE /offers/o2': undefined, 'DELETE /offers/o3': undefined };

    it('takes a single line, and writes them all down as the printer says', async () => {
      const { wrapper, bodies, asked } = await start(() => [], () => THREE, {}, WRITE);
      expect(lines(wrapper)).toEqual(['Game3 finished prints, U1, Dec 19 to 23, 3 h 00 min, 600 gSee them one by one']);
      await click('Write all down: Game');
      const sent = bodies('POST /projects/p1/prints');
      // The oldest first, as they were made.
      expect(sent.map((one) => (one as { offer: string }).offer)).toEqual(['o1', 'o2', 'o3']);
      expect(sent[0]).toEqual({
        result: 'success', printed_at: '2026-12-19T10:00:00Z', version: { file_id: 'f1', number: 1 }, plate: null, printer: 'U1',
        seconds: 3600, grams: 200, failed_pieces: [], notes: '', offer: 'o1',
      });
      expect(useSession().journal).toBe('used');
      // The rest of the page shows them.
      expect(asked('GET /prints')).toBe(1);
    });

    it('finds their spools as someone would, and does without them', async () => {
      const spool = { id: '7', source: 'Spoolman', name: 'Black', material: 'PLA', color: '#111111', left: 500, used_at: null };
      let away = false;
      const { bodies } = await start(() => [], () => THREE.slice(1), {}, { ...WRITE, 'GET /spools': () => (away ? fail(503, 'unavailable') : [spool]) });
      useSession().features = ['printer_source', 'filament_source'];
      await click('Write all down: Game');
      expect(bodies('POST /projects/p1/prints')).toMatchObject([{ spools: [{ id: '7', grams: 200 }] }, { spools: [{ id: '7', grams: 200 }] }]);
      away = true;
      await click('Write all down: Game');
      expect(bodies('POST /projects/p1/prints').at(-1)).not.toHaveProperty('spools');
    });

    it('does not write twice what was answered from somewhere else', async () => {
      let list = THREE;
      const { wrapper, bodies } = await start(() => [], () => list, {}, WRITE);
      list = THREE.slice(2);
      await click('Write all down: Game');
      expect(bodies('POST /projects/p1/prints')).toMatchObject([{ offer: 'o1' }]);
      expect(lines(wrapper)).toHaveLength(1);
    });

    it('keeps those that could not be written', async () => {
      const left = [...THREE];
      const { wrapper } = await start(() => [], () => left, {}, {
        ...WRITE, 'POST /projects/p1/prints': () => (left.length < 3 ? fail(507, 'disk_full') : (left.pop(), { id: 'new' })),
      });
      await click('Write all down: Game');
      expect(wrapper.get('[role="alert"]').text()).toContain(en.errors.disk_full);
      expect(lines(wrapper)[0]).toContain('2 finished prints');
    });

    it('opens one by one', async () => {
      const { wrapper, asked } = await start(() => [], () => THREE, {}, WRITE);
      await click('See them one by one');
      expect(lines(wrapper)).toHaveLength(4);
      expect(lines(wrapper)[1]).toMatch(/^GameFinished, U1, Dec 23, 2026.* 1 h 00 min, 200 g$/);
      const crosses = wrapper.findAll('button.decline');
      await crosses[2]?.trigger('click');
      await flushPromises();
      expect(asked('DELETE /offers/o2')).toBe(1);
      expect(lines(wrapper)).toHaveLength(3);
      await click('Close the list');
      expect(lines(wrapper)).toHaveLength(1);
    });

    it('asks before it leaves them all out', async () => {
      const requests = await start(() => [], () => THREE, {}, WRITE);
      await click('Do not write down: Game');
      expect(dialog().text()).toContain('Do not write these 3 prints down?');
      await click('Cancel');
      expect(requests.asked('DELETE /offers/o1')).toBe(0);
      await click('Do not write down: Game');
      await click('Do not write down');
      expect(['o1', 'o2', 'o3'].map((id) => requests.asked(`DELETE /offers/${id}`))).toEqual([1, 1, 1]);
      expect(requests.wrapper.text()).not.toContain('To write down?');
      expect(page.find('[role="dialog"]').exists()).toBe(false);
    });

    it('leaves apart what someone has to look at', async () => {
      const { wrapper } = await start(() => [], () => [
        ended('a', '2026-12-23T10:00:00Z', { result: 'partial', stopped: ['HIPS'], pieces: 4 }),
        ended('b', '2026-12-23T09:00:00Z', { result: 'partial', stopped: ['HIPS', 'ARMS'], pieces: null }),
        ended('c', '2026-12-22T10:00:00Z', { result: 'failed' }),
        // Which plate it was, nobody knows.
        ended('d', '2026-12-22T09:00:00Z', { plates: 3 }),
        ended('e', '2026-12-22T08:00:00Z', { plates: 3 }),
        ended('f', '2026-12-22T07:00:00Z', { version: null }),
        // Two printers, the same day.
        ended('g', '2026-12-21T10:00:00Z', { plate: 2, plates: 3, printer: 'Voron' }),
        ended('h', '2026-12-21T09:00:00Z', { plate: 2, plates: 3, seconds: null, grams: null }),
        // Nobody saw them end: each one needs its date.
        ended('i', '2026-12-21T08:00:00Z', { dated: false }),
        ended('j', '2026-12-21T07:00:00Z', { dated: false }),
      ]);
      expect(lines(wrapper).map((one) => one.replace(/, U1.*/, ''))).toEqual([
        'Game1 object of 4 stopped by the printer', 'Game2 objects stopped by the printer', 'GameStopped', 'GameFinished', 'GameFinished', 'GameFinished',
        'Game, Plate 22 finished prints, Voron and U1, Dec 21, 1 h 00 min, 200 gSee them one by one'.replace(/, U1.*/, ''),
        'GameFinished', 'GameFinished',
      ]);
      expect(lines(wrapper).at(-1)).toBe('GameFinished, U1, date not known, 1 h 00 min, 200 g');
      expect(lines(wrapper).at(-3)).toContain('2 finished prints, Voron and U1, Dec 21, 1 h 00 min, 200 g');
    });
  });

  describe('with a print that nobody recognises', () => {
    const TWO = [SUMMARY, { ...SUMMARY, id: 'p2', title: 'Vase' }, { ...SUMMARY, id: 'p3', title: 'Read', role: 'viewer' }, { ...SUMMARY, id: 'p4', title: 'Empty', files: 0 }];
    const MESH = { ...PROJECT.files[0], id: 'f0', name: 'mesh.stl', versions: [{ ...version, details: null }] };
    const SLICED = { ...PROJECT.files[0], id: 'f2', name: 'vase.gcode', role: 'sliced', versions: [version, { ...version, number: 2 }] };
    const VASE = { ...PROJECT, id: 'p2', title: 'Vase', files: [MESH, SLICED] };
    const ask = (fits: FittingFile[], routes = {}, unknown = UNKNOWN) => start(() => [unknown], () => [], {}, {
      'GET /projects': TWO, 'GET /printers/u1/fits': fits, 'GET /projects/p1': PROJECT, 'GET /projects/p2': VASE,
      'PUT /printers/u1/job': undefined, ...routes,
    });
    const options = (label: string) => field(label).findAll('option').map((one) => one.text());

    it('gives its name to who gets it, and to nobody else', async () => {
      const { wrapper } = await ask([], {}, { ...UNKNOWN, file: 'red mug_PLA_3h1m.gcode' });
      expect(wrapper.text()).toContain('red mug_PLA_3h1m.gcode');
      await click('Choose its project: U1');
      expect(dialog().text()).toContain('red mug_PLA_3h1m.gcode');
      wrapper.unmount();
      const member = await ask([]);
      expect(member.wrapper.text()).toContain('U1 prints something else');
      expect(member.wrapper.text()).not.toContain('red mug');
    });

    it('takes a project, then its sliced file, and looks again', async () => {
      const { bodies, asked } = await ask([]);
      await click('Choose its project: U1');
      // Those that can be changed, and that have something to print.
      expect(options('Project')).toEqual(['To choose', 'Game', 'Vase']);
      expect(field('Project').element.value).toBe('');
      expect(field('Project').attributes('required')).toBeDefined();
      await field('Project').setValue('p2');
      await flushPromises();
      expect(options('File')).toEqual(['vase.gcode, v2', 'vase.gcode, v1', 'mesh.stl, v1']);
      await field('Plate').setValue('2');
      await submit();
      expect(bodies('PUT /printers/u1/job')).toEqual([{ project_id: 'p2', version: { file_id: 'f2', number: 2 }, plate: 2 }]);
      expect(page.find('[role="dialog"]').exists()).toBe(false);
      expect(asked('GET /printers')).toBe(2);
    });

    it('proposes those that it fits first', async () => {
      const { bodies } = await ask([
        { project_id: 'p2', version: { file_id: 'f2', number: 1 }, plate: 2 },
        { project_id: 'p1', version: { file_id: 'f1', number: 1 }, plate: null },
      ]);
      await click('Choose its project: U1');
      expect(dialog().text()).toContain('It could come from several projects.');
      expect(field('Project').element.value).toBe('p2');
      expect(field('File').element.value).toBe('f2/1');
      expect(field('Plate').element.value).toBe('2');
      // A file without plates has none to choose.
      await field('File').setValue('f0/1');
      expect(dialog().findAll('label').map((one) => one.text())).toEqual(['Project', 'File']);
      await submit();
      expect(bodies('PUT /printers/u1/job')).toEqual([{ project_id: 'p2', version: { file_id: 'f0', number: 1 }, plate: null }]);
    });

    it('keeps the last project that was chosen, whatever answers last', async () => {
      let answer: (project: unknown) => void = () => undefined;
      await ask([], { 'GET /projects/p1': () => new Promise((resolve) => (answer = resolve)) });
      await click('Choose its project: U1');
      await field('Project').setValue('p1');
      await field('Project').setValue('p2');
      await flushPromises();
      answer(PROJECT);
      await flushPromises();
      expect(options('File')).toContain('vase.gcode, v2');
      await field('Project').setValue('');
      expect(dialog().findAll('label').map((one) => one.text())).toEqual(['Project']);
    });

    it('says that it ended in the meantime', async () => {
      await ask([], { 'PUT /printers/u1/job': () => fail(409, 'job_gone') });
      await click('Choose its project: U1');
      await field('Project').setValue('p1');
      await flushPromises();
      await submit();
      expect(dialog().get('[role="alert"]').text()).toBe(en.errors.job_gone);
    });

    it('asks nothing when there is no project to choose', async () => {
      const { wrapper } = await ask([], { 'GET /projects': [TWO[2], TWO[3]] });
      expect(wrapper.text()).toContain('U1 prints something else');
      expect(wrapper.text()).not.toContain('Choose its project');
    });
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
  it('starts with what really happened', async () => {
    const requests = serve({
      'GET /projects/p1': PROJECT, 'GET /offers': [OFFER], 'GET /prints': [], 'POST /projects/p1/prints': { id: 'new' },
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

  it('asks for the date when nobody saw it end', async () => {
    const offer: Offer = { ...OFFER, clue: 'picture', dated: false, result: 'success', seconds: null };
    const spool = { id: '7', source: 'Spoolman', name: 'Black', material: 'PLA', color: '#111111', left: 500, used_at: '2026-12-21T17:00:00Z' };
    const twin = { ...spool, id: '8', used_at: '2026-12-01T10:00:00Z' };
    const requests = serve({
      'GET /projects/p1': PROJECT, 'GET /offers': [offer], 'GET /prints': [], 'GET /spools': [spool, twin], 'POST /projects/p1/prints': { id: 'new' },
    });
    await router.push('/projects/p1?offer=o1');
    await open(ProjectView, {}, 'unused');
    useSession().features = ['printer_source', 'filament_source'];
    await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true), { timeout: 4000 });
    await flushPromises();
    expect(dialog().get('details').attributes('open')).toBeDefined();
    expect(dialog().text()).toContain('The printer does not say when it ended.');
    // The file says how long it takes. The spool that was used around then would be a guess.
    expect(field('Minutes').element.value).toBe('2');
    await submit();
    expect(requests.find(({ route }) => route === 'POST /projects/p1/prints')?.body).toMatchObject({
      offer: 'o1', seconds: 120, spools: [], printed_at: '2026-12-21T17:19:00.000Z',
    });
  });

  it('opens nothing for an offer that is gone', async () => {
    serve({ 'GET /projects/p1': PROJECT, 'GET /offers': [] });
    await router.push('/projects/p1?offer=o1');
    await open(ProjectView, {}, 'unused');
    await vi.waitFor(() => expect(router.currentRoute.value.query.offer).toBeUndefined(), { timeout: 4000 });
    expect(page.find('[role="dialog"]').exists()).toBe(false);
  });
});

describe('filling a print in from the printer', () => {
  const DONE: RememberedJob = {
    printer: 'U1', printed_at: '2026-12-21T17:19:00Z', result: 'failed', seconds: 5400, grams: 12.5,
    filament: [{ material: 'PLA', color: '#111111', grams: 12.5, loaded: false }], file: null, version: null, plate: null, offer: null,
  };
  const day = (number: number, more: Partial<RememberedJob> = {}): RememberedJob =>
    ({ ...DONE, printed_at: `2026-12-${number}T10:00:00Z`, ...more });
  const START = 'Fill in from the printer';

  async function start(memory: unknown, account = {}) {
    const requests = serve({
      'GET /projects/p1': PROJECT, 'GET /prints': [], 'POST /projects/p1/prints': { id: 'new' },
      'GET /projects/p1/printer-jobs': memory,
    });
    await router.push('/projects/p1');
    await open(ProjectView, account, 'unused');
    useSession().features = ['printer_source'];
    await click('Write a print down');
    const sent = (route: string) => requests.filter((one) => one.route === route).map(({ body }) => body);
    return { sent, saved: () => sent('POST /projects/p1/prints').at(-1) };
  }
  const lines = () => dialog().findAll('ul[aria-label="Last prints of the printers"] button');
  const take = async (index: number) => {
    await lines()[index]?.trigger('click');
    await flushPromises();
  };
  const memory = (...jobs: RememberedJob[]): PrinterMemory => ({ jobs, away: [] });

  it('reads the printers only when asked, and takes what one says', async () => {
    const { sent, saved } = await start(memory(day(20, { result: 'success', seconds: null, grams: null, filament: [] }), DONE));
    expect(sent('GET /projects/p1/printer-jobs')).toHaveLength(0);
    await click(START);
    expect(lines()[0]?.text()).toMatch(/^Finished.*U1$/);
    expect(lines()[1]?.text()).toMatch(/^Stopped.*U1, 1 h 30 min, 13 g$/);
    await field('Plate').setValue('2');
    await take(1);
    expect(lines()).toHaveLength(0);
    expect(dialog().text()).toContain('Filled in with the print of');
    // The list went away with what had the focus.
    expect(document.activeElement?.textContent).toBe(START);
    await submit();
    expect(saved()).toMatchObject({
      result: 'failed', printer: 'U1', plate: 2, seconds: 5400, grams: 12.5, printed_at: '2026-12-21T17:19:00.000Z',
      version: { file_id: 'f1', number: 1 },
    });
    expect(saved()).not.toHaveProperty('offer');
  });

  it('knows the file by its name, and answers what was proposed', async () => {
    const { saved } = await start(memory({ ...DONE, version: { file_id: 'f1', number: 1 }, plate: 2, offer: 'o1' }));
    await click(START);
    // Its name in the project, for who does not get the one on the printer.
    expect(lines()[0]?.text()).toContain('game.3mf');
    await take(0);
    expect(field('Plate').element.value).toBe('2');
    await submit();
    expect(saved()).toMatchObject({ offer: 'o1', plate: 2 });
  });

  it('keeps nothing of the first choice after a second one', async () => {
    const { saved } = await start(memory({ ...DONE, offer: 'o1' }, day(20, { result: 'success', seconds: 60, grams: null, filament: [] })));
    await click(START);
    await take(0);
    await click(START);
    await take(1);
    await submit();
    expect(saved()).toMatchObject({ result: 'success', seconds: 60, grams: 1 });
    expect(saved()).not.toHaveProperty('offer');
  });

  it('shows the last ones first, with the names when they are given', async () => {
    await start(memory(...[20, 19, 18, 17, 16, 15].map((one) => day(one, { file: `cube ${one}.gcode` }))));
    await click(START);
    expect(lines()).toHaveLength(4);
    expect(lines()[0]?.text()).toContain('cube 20.gcode');
    await click('Show older ones');
    expect(lines()).toHaveLength(6);
    // The same button closes the list.
    await click(START);
    expect(lines()).toHaveLength(0);
  });

  it('says why there is nothing to choose', async () => {
    let answer: unknown = memory();
    await start(() => answer);
    await click(START);
    expect(dialog().get('.memory').text()).toContain('No print to take');
    await click(START);
    answer = { jobs: [], away: ['U1'] };
    await click(START);
    expect(dialog().get('.memory').text()).toBe('U1 is off, or out of reach');
    await click(START);
    answer = fail(503, 'unavailable');
    await click(START);
    expect(dialog().get('.memory').text()).toBe(en.errors.unavailable);
  });

  it('is not proposed without a printer', async () => {
    await start(memory());
    expect(dialog().text()).toContain(START);
    useSession().features = [];
    await flushPromises();
    expect(dialog().text()).not.toContain(START);
  });

  it('is not proposed for a print that a printer proposes already', async () => {
    serve({ 'GET /projects/p1': PROJECT, 'GET /offers': [OFFER], 'GET /prints': [] });
    await router.push('/projects/p1?offer=o1');
    await open(ProjectView, {}, 'unused');
    useSession().features = ['printer_source'];
    await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true), { timeout: 4000 });
    expect(dialog().text()).not.toContain(START);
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

  it('needs the code of some, and keeps it', async () => {
    const [address, key] = fields;
    if (!address || !key) throw new Error('unreachable');
    const its = [{ ...address, name: 'host', kind: 'text' as const }, { ...key, name: 'code', required: true }];
    const bambu = { id: 'bambulab', fields: its, texts: { en: { name: 'Bambu Lab', host: 'Address', code: 'Access code' } } };
    const known = { ...u1, name: 'Mini', kind: 'bambulab', fields: its.map((one) => ({ ...one, known: true, value: one.name === 'host' ? 'mini' : null })) };
    let list: PrinterSetup['printers'] = [];
    const requests = serve({
      'GET /printers/setup': () => ({ ...plain, kinds: [bambu, ...kinds], printers: list }), 'GET /session': signedIn(), 'GET /printers': [],
      'POST /printers': () => (list = [known])[0], 'PUT /printers/u1': known,
    });
    await open(PrintersPage);
    await click('Add a printer');
    // What was typed for one kind is not sent for another.
    await field('Kind').setValue('moonraker');
    await field('Address').setValue('http://mini:7125');
    await field('Kind').setValue('bambulab');
    await field('Name').setValue('Mini');
    await field('Address').setValue('mini');
    expect(field('Access code').attributes('required')).toBeDefined();
    await field('Access code').setValue('12345678');
    await submit();
    expect(requests.find(({ route }) => route === 'POST /printers')?.body).toEqual({
      kind: 'bambulab', name: 'Mini', settings: { host: 'mini', code: '12345678' }, costs: {},
    });
    // Nothing works without it: it can be changed, and not erased.
    await click('Set up: Mini');
    expect(field('Access code').attributes('required')).toBeUndefined();
    expect(field('Access code').attributes('placeholder')).toBeTruthy();
    expect(dialog().text()).not.toContain('Forget what is saved');
    await submit();
    expect(requests.find(({ route }) => route === 'PUT /printers/u1')?.body).toEqual({ name: 'Mini', settings: { host: 'mini' }, costs: {} });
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
