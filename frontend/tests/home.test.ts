import { flushPromises, type VueWrapper } from '@vue/test-utils';
import { defineComponent, h } from 'vue';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { useSession } from '@/stores/session';
import HomeView from '@/views/HomeView.vue';

import { open, serve } from './server';

const summary = (title: string, status = 'active') => ({
  id: title.toLowerCase(), title, status, role: 'owner', updated_at: '2026-12-21T18:00:00Z', tags: [],
  files: 1, version: 1, cover: null, object: null,
});
const FILE = {
  project_id: 'lamp', project: 'Lamp', file_id: 'f1', name: 'arm.stl', role: 'mesh', number: 2, sent_as: null,
  comment: '', created_at: '2026-12-21T18:00:00Z', object: null, cost: null,
};
const PRINT = {
  project_id: 'lamp', project: 'Lamp', editable: true, object: null,
  print: {
    id: 'pr1', result: 'success', printed_at: '2026-12-20T18:00:00Z', file_name: 'arm.gcode', number: 1, plate: null,
    seconds: 60, grams: 4, version: null, photos: [], spools: [], failed_pieces: [], lost: null,
  },
};
const PRINTER = {
  id: 'u1', name: 'U1', activity: 'printing', progress: 0.5, left: 600, job: null, unknown: false, file: null,
};
const OFFER = {
  id: 'o1', project_id: 'lamp', project: 'Lamp', version: { file_id: 'f1', number: 1 }, file_name: 'arm.gcode', number: 1,
  plate: null, sure: true, clue: null, dated: true, printer: 'U1', printed_at: '2026-12-21T17:19:00Z', result: 'success', seconds: 60, grams: 4,
  object: null, filament: [], stopped: [], plates: 1, pieces: null,
};
const WAITING = {
  id: 'w1', name: 'hook.stl', size: 1200, created_at: '2026-12-24T09:00:00Z', analysis: 'none',
  picture: { width: 800, height: 600, scale: 0.2, color: '#e8e6e0', side: 0, tag: 't1' }, plate: null, title: 'Hook',
  places: [{ project_id: 'lamp', project: 'Lamp', file_id: 'f1', file: 'arm.stl', number: 3, mine: true }], known: null,
};
const SIX = ['Lamp', 'Vase', 'Gear', 'Tray', 'Knob', 'Case'].map((title) => summary(title));

/** A screen whose width changes: `turn(false)` makes it narrow. */
function screen(wide: boolean) {
  const heard = new Set<() => void>();
  const media = {
    matches: wide,
    addEventListener: (_: string, listener: () => void) => heard.add(listener),
    removeEventListener: (_: string, listener: () => void) => heard.delete(listener),
  };
  const other = { matches: false, addEventListener() {}, removeEventListener() {} };
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query) => (query === '(width >= 64rem)' ? media : other) as unknown as MediaQueryList,
  );
  return {
    heard,
    async turn(now: boolean) {
      media.matches = now;
      for (const listener of heard) listener();
      await flushPromises();
    },
  };
}

const Page = defineComponent({
  setup() {
    useSession().features = ['printer_source'];
    return () => h(HomeView);
  },
});
async function start(routes = {}) {
  serve({
    'GET /projects': SIX, 'GET /recent-files': [FILE], 'GET /prints': [PRINT], 'GET /printers': [PRINTER],
    'GET /offers': [OFFER], 'GET /waiting': [WAITING], 'HEAD /health': undefined, ...routes,
  });
  const wrapper = await open(Page, {}, 'used');
  await flushPromises();
  return wrapper;
}
/** What the page shows, in the order in which a keyboard meets it. */
const parts = (inside: VueWrapper, where = '.home') =>
  inside.get(where).findAll('h2, ul[aria-label="Printers at work"]').map((one) => (one.element.tagName === 'UL' ? 'Printers' : one.text()));

describe('the layout of the home page', () => {
  beforeEach(() => vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] }));

  it('starts with what changes on a phone', async () => {
    screen(false);
    expect(parts(await start())).toEqual(['Printers', 'To write down?', 'To sort', 'In progress', 'Last files', 'Last prints']);
  });

  it('starts with the projects on a computer, and ends with the last prints next to the last files', async () => {
    screen(true);
    const wrapper = await start();
    expect(parts(wrapper)).toEqual(['In progress', 'Printers', 'To write down?', 'To sort', 'Last prints', 'Last files']);
    // The printers have a line of their own, and nothing above the lists is in one of the two columns.
    expect(wrapper.get('ul[aria-label="Printers at work"]').element.parentElement?.className).toBe('home');
    expect(parts(wrapper, '.lists')).toEqual(['Last prints', 'Last files']);
    expect(wrapper.find('.few').exists()).toBe(false);
  });

  it('has no line for printers when none prints', async () => {
    screen(true);
    const idle = { ...PRINTER, activity: 'idle', progress: null, left: null };
    const wrapper = await start({ 'GET /printers': [idle] });
    expect(parts(wrapper)).toEqual(['In progress', 'To write down?', 'To sort', 'Last prints', 'Last files']);
    expect(wrapper.get('.waiting').text()).toBe('U1 at rest');
  });

  it.each([
    [3, [], ['In progress', 'Last files', 'Printers', 'To write down?', 'To sort'], true],
    [4, [], ['In progress', 'Printers', 'To write down?', 'To sort', 'Last files'], false],
    [3, [PRINT], ['In progress', 'Printers', 'To write down?', 'To sort', 'Last prints', 'Last files'], false],
  ])('with %i projects in progress and prints %j, shows %j', async (count, prints, expected, few) => {
    screen(true);
    const wrapper = await start({ 'GET /projects': [...SIX.slice(0, count), summary('Old', 'done')], 'GET /prints': prints });
    expect(parts(wrapper)).toEqual(expected);
    expect(wrapper.find('.few').exists()).toBe(few);
  });

  it('leaves no column for what is not there', async () => {
    screen(true);
    const wrapper = await start({
      'GET /prints': [], 'GET /printers': [], 'GET /offers': [], 'GET /waiting': [], 'GET /recent-files': [],
    });
    expect(parts(wrapper)).toEqual(['In progress']);
    // The style sheet hides them.
    expect(wrapper.get('.tasks').element.matches(':empty')).toBe(true);
    expect(wrapper.get('.lists').element.matches(':empty')).toBe(true);
  });

  it('says so when nothing is in progress', async () => {
    screen(true);
    const wrapper = await start({ 'GET /projects': [summary('Old', 'done')] });
    expect(wrapper.get('.active').text()).toContain('No project in progress.');
  });

  it('keeps what was chosen when a tablet turns', async () => {
    const { turn, heard } = screen(false);
    const wrapper = await start({ 'GET /printers': [{ ...PRINTER, unknown: true }], 'GET /printers/u1/fits': [] });
    const list = () => wrapper.get<HTMLSelectElement>('.tasks select');
    const before = list().element;
    const other = [...before.options].find((one) => one.value !== before.value)?.value;
    await list().setValue(other);
    await turn(true);
    expect(parts(wrapper)[0]).toBe('In progress');
    expect(list().element).toBe(before);
    expect(list().element.value).toBe(other);
    await turn(false);
    expect(parts(wrapper)[0]).toBe('Printers');
    expect(list().element.value).toBe(other);
    // Nor does a window that was open close.
    await wrapper.get('button[aria-label="Choose its project: U1"]').trigger('click');
    await flushPromises();
    const dialog = document.querySelector('[role="dialog"]');
    expect(dialog?.textContent).toContain('Choose its project');
    await turn(true);
    expect(document.querySelector('[role="dialog"]')).toBe(dialog);
    wrapper.unmount();
    expect(heard.size).toBe(0);
  });
});
