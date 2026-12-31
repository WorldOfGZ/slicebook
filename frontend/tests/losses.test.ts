import { flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Losses, PoorerFile } from '@/api/client';
import PoorerFiles from '@/views/settings/PoorerFiles.vue';

import { fail, open, serve } from './server';

const PATH = '/library/losses';
const losses = (more: Partial<Losses> = {}): Losses => ({ pending: 0, files: [], more: 0, ...more });
const poorer = (file: string, lost: PoorerFile['lost'], number = 1): PoorerFile => ({
  project_id: 'p1', project: 'Lamp', file_id: file, file, number, lost,
});
const ARM = poorer('arm.gcode.3mf', [
  { what: 'printer', plate: null }, { what: 'picture', plate: 2 }, { what: 'weight', plate: 2 }, { what: 'picture', plate: 3 },
]);

async function start(routes: Record<string, unknown>) {
  const requests = serve(routes);
  const wrapper = await open(PoorerFiles);
  await flushPromises();
  const click = async (text: string) => {
    const found = [...document.querySelectorAll<HTMLElement>('button, [role="menuitem"]')].filter(
      (one) => one.textContent?.trim() === text,
    ).at(-1);
    if (!found) throw new Error(`no button "${text}"`);
    found.click();
    await flushPromises();
  };
  const asked = () => requests.map(({ route }) => route);
  return { wrapper, asked, click };
}

describe('the files that say less than before', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('says that there is none, without anything to do', async () => {
    const { wrapper, asked } = await start({ [`GET ${PATH}`]: losses() });
    expect(wrapper.get('[role="status"]').text()).toBe('No file says less than before.');
    expect(wrapper.find('button').exists()).toBe(false);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(asked()).toEqual([`GET ${PATH}`]);
  });

  it('waits for the files that are still to be read before it says so', async () => {
    const answers = [losses({ pending: 1200 }), losses({ pending: 1 }), losses()];
    const { wrapper } = await start({ [`GET ${PATH}`]: () => answers.shift() });
    expect(wrapper.get('[role="status"]').text()).toBe('1,200 files are still to be read.');
    await vi.advanceTimersByTimeAsync(2000);
    expect(wrapper.get('[role="status"]').text()).toBe('1 file is still to be read.');
    await vi.advanceTimersByTimeAsync(2000);
    expect(wrapper.get('[role="status"]').text()).toBe('No file says less than before.');
    // Nobody asks any more.
    await vi.advanceTimersByTimeAsync(10_000);
    expect(answers).toEqual([]);
  });

  it('asks nothing once the page is left', async () => {
    const { wrapper, asked } = await start({ [`GET ${PATH}`]: losses({ pending: 3 }) });
    wrapper.unmount();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(asked()).toHaveLength(1);
  });

  it('names what is missing, and leads to the file and to the logs', async () => {
    const plate = poorer('plate.gcode', [{ what: 'time', plate: 1 }, { what: 'supports', plate: null }], 3);
    const { wrapper } = await start({ [`GET ${PATH}`]: losses({ files: [ARM, plate], more: 1500 }) });
    expect(wrapper.get('[role="status"]').text()).toBe('1,502 files say less than before.');
    const rows = wrapper.findAll('li');
    expect(rows.map((one) => one.get('strong').text())).toEqual(['arm.gcode.3mf, v1', 'plate.gcode, v3']);
    expect(rows[0]?.text()).toContain('Missing: printer, picture (plates 2, 3), weight (plate 2).');
    // A G-code has a single plate.
    expect(rows[1]?.text()).toContain('Missing: time, supports.');
    expect(wrapper.findAll('a').map((one) => one.attributes('href'))).toEqual([
      '/settings/logs', '/projects/p1?file=arm.gcode.3mf', '/projects/p1?file=plate.gcode',
    ]);
    expect(wrapper.text()).toContain('And 1,500 more.');
  });

  it('says that a file could not be read at all', async () => {
    const file = poorer('arm.3mf', [{ what: 'reading', plate: null }]);
    const { wrapper } = await start({ [`GET ${PATH}`]: losses({ files: [file] }) });
    expect(wrapper.get('[role="status"]').text()).toBe('One file says less than before.');
    expect(wrapper.get('li').text()).toContain('it could not be read (what it said before is still shown)');
  });

  it('has them read again', async () => {
    const answers = [losses({ files: [ARM] }), losses()];
    const { wrapper, click } = await start({
      [`GET ${PATH}`]: () => answers.shift(), [`POST ${PATH}`]: losses({ files: [ARM], pending: 1 }),
    });
    await click('Read them again');
    expect(wrapper.get('[role="status"]').text()).toContain('1 file is still to be read.');
    expect(wrapper.findAll('button').find((one) => one.text() === 'Read them again')?.attributes('disabled')).toBeDefined();
    await vi.advanceTimersByTimeAsync(2000);
    expect(wrapper.get('[role="status"]').text()).toBe('No file says less than before.');
  });

  it('is emptied after a question', async () => {
    let refused = true;
    const { wrapper, asked, click } = await start({
      [`GET ${PATH}`]: losses({ files: [ARM] }),
      [`DELETE ${PATH}`]: () => (refused ? fail(500, 'internal') : losses()),
    });
    await wrapper.get('[aria-haspopup="menu"]').trigger('click');
    await click('Empty the list');
    expect(asked()).not.toContain(`DELETE ${PATH}`);
    await click('Empty the list');
    // It stays open, with the reason.
    expect(document.querySelector('[role="alertdialog"], [role="dialog"], dialog')).not.toBeNull();
    expect(wrapper.findAll('li')).toHaveLength(1);
    refused = false;
    await click('Empty the list');
    expect(wrapper.get('[role="status"]').text()).toBe('No file says less than before.');
  });

  it('says when the server does not answer', async () => {
    const { wrapper } = await start({ [`GET ${PATH}`]: fail(500, 'internal') });
    expect(wrapper.get('[role="alert"]').text()).not.toBe('');
    expect(wrapper.find('[role="status"]').exists()).toBe(false);
  });
});
