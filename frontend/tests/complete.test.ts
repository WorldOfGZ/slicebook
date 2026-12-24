import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { describe, expect, it, vi } from 'vitest';

import type { Project, ProjectFile, Version } from '@/api/client';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import ProjectView from '@/views/project/ProjectView.vue';

import { agree, EMPTY, fail, open, serve, signedIn } from './server';

vi.mock('@/three/read', () => ({ formatOf: () => undefined }));

const page = new DOMWrapper(document.body);
/** The last one that opened, over the list. */
const dialog = () => {
  const found = page.findAll('[role="dialog"]').at(-1);
  if (!found) throw new Error('no window');
  return found;
};

const VERSION: Version = {
  number: 1, size: 1000, sha256: 'hash', sent_as: null, comment: '', created_at: '2026-12-21T18:00:00Z', author: 'owner',
  analysis: 'done', details: null, shape: null, picture: null, light: [], cost: null, side: 0, sources: [],
};
const file = (name: string, role: ProjectFile['role'], quantity: number): ProjectFile => ({
  id: name, name, role, color: null, cleaned: true, good: null, quantity, versions: [VERSION],
});
const counted = (name: string, seconds: number, grams: number, total: number | null) => ({ file_id: name, number: 1, seconds, grams, total });
const SCREW = { id: 'h1', name: 'M3 screw', quantity: 8, price: 0.05 };
const MAGNET = { id: 'h2', name: 'Magnet', quantity: 2, price: null };
const FILES = [file('arm.gcode', 'sliced', 4), file('base.gcode', 'sliced', 1), file('trial.gcode', 'sliced', 0), file('arm.stl', 'mesh', 1)];
const COMPLETE = {
  files: [counted('arm.gcode', 37440, 164.8, 3.28), counted('base.gcode', 9360, 41.2, 0.82)],
  hardware: 0.4, total: 4.5, price: 9, currency: 'EUR',
};

/** The page of the project, then the window that its menu opens. */
async function start(more: Partial<Project> = {}, routes: Parameters<typeof serve>[0] = {}) {
  const requests = await visit(more, routes);
  await choose('One complete object');
  return requests;
}
async function visit(more: Partial<Project> = {}, routes: Parameters<typeof serve>[0] = {}) {
  const project: Project = {
    id: 'p1', title: 'Lamp', description: '', status: 'active', role: 'owner', tags: [], cover: null, folder: 'lamp',
    created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z', files: FILES, notes: [], photos: [], links: [], prints: [],
    hardware: [SCREW, MAGNET], complete: COMPLETE, made: null, members: [{ user_id: 'owner-id', username: 'owner', role: 'owner' }], ...more,
  };
  const requests = serve({ 'GET /projects/p1': project, 'GET /hardware': [], ...routes });
  setActivePinia(createPinia());
  useSession().apply(signedIn());
  await router.push('/projects/p1');
  await open(ProjectView);
  return requests;
}
const list = () => page.findAll('[role="dialog"]').find((one) => one.get('h2').text() === 'One complete object');
const lines = () => list()?.findAll('li').map((line) => line.findAll('.times, .text > *, .amount').map((one) => one.text()).filter(Boolean).join(' | '));

async function click(label: string, where: Pick<DOMWrapper<Element>, 'findAll'> = page): Promise<void> {
  const button = where.findAll('button').find((one) => (one.attributes('aria-label') ?? one.text()) === label);
  if (!button) throw new Error(`no button "${label}"`);
  await button.trigger('click');
  await flushPromises();
}
async function openMenu(of = 'Project actions'): Promise<void> {
  // A test may open the page twice.
  await page.findAll(`[aria-label="${of}"]`).at(-1)?.trigger('keydown', { key: 'Enter' });
  await flushPromises();
}
async function menu(): Promise<string[]> {
  await openMenu();
  const items = page.findAll('[role="menuitem"]').map((one) => one.text());
  await page.get('[role="menu"]').trigger('keydown', { key: 'Escape' });
  await flushPromises();
  return items;
}
async function choose(label: string, of?: string): Promise<void> {
  await openMenu(of);
  await page.findAll('[role="menuitem"]').find((one) => one.text() === label)?.trigger('click');
  await flushPromises();
}
/** What the details of a file say of the whole object. */
const row = () => page.findAll('.details dl > div').map((one) => one.text()).find((text) => /complete object/i.test(text));
const field = (label: string) => {
  const found = dialog().findAll('label').find((one) => one.text() === label);
  if (!found) throw new Error(`no field "${label}"`);
  return dialog().get<HTMLInputElement>(`#${found.attributes('for')}`);
};
const save = async () => {
  await dialog().get('form').trigger('submit');
  await flushPromises();
};

describe('a complete object', () => {
  it('lists what is printed, then what is bought, and adds it up', async () => {
    await start();
    expect(lines()).toEqual([
      '4 x | arm.gcode | 10 h 24 min, 165 g | €3.28',
      '1 x | base.gcode | 2 h 36 min, 41 g | €0.82',
      '0 x | trial.gcode | Not counted',
      '8 x | M3 screw | €0.05 each | €0.40',
      '2 x | Magnet | No price',
      'Total | 13 h 00 min, 206 g | €4.50',
      '€9.00',
    ]);
    expect(list()?.text()).toContain('Selling price');
    // In the list of the files, only what is not simply one says it.
    const labels = page.findAll('.list li').map((one) => one.findAll('.label').slice(1).map((label) => label.text()));
    expect(labels).toEqual([['4 x'], [], ['Not counted'], []]);
  });

  it('says how many, without a word of money, while nothing works costs out', async () => {
    const free = { ...COMPLETE, files: COMPLETE.files.map((one) => ({ ...one, total: null })), total: null, price: null, currency: null };
    await start({ complete: free });
    expect(lines()).toEqual([
      '4 x | arm.gcode | 10 h 24 min, 165 g', '1 x | base.gcode | 2 h 36 min, 41 g', '0 x | trial.gcode | Not counted', '8 x | M3 screw', '2 x | Magnet', 'Total | 13 h 00 min, 206 g',
    ]);
    await click('Add hardware');
    expect(dialog().findAll('label').map((one) => one.text())).toEqual(['Name', 'Quantity']);
  });

  it('is only an invitation while a single print makes it all', async () => {
    await start({ files: [file('arm.gcode', 'sliced', 1)], hardware: [], complete: { ...COMPLETE, files: [counted('arm.gcode', 9360, 41.2, 0.82)], hardware: null } });
    expect(list()?.text()).toContain('Screws, inserts, magnets');
    // Nothing to add up.
    expect(lines()).toEqual(['1 x | arm.gcode | 2 h 36 min, 41 g | €0.82']);
  });

  it('is not there for someone who can only look, when there is nothing to see', async () => {
    const alone = { files: [file('arm.gcode', 'sliced', 1)], hardware: [], complete: { ...COMPLETE, files: [counted('arm.gcode', 9360, 41.2, 0.82)] } };
    await visit({ role: 'viewer', ...alone });
    expect(row()).toBeUndefined();
    expect(await menu()).not.toContain('One complete object');
    // Someone who can add screws needs a way in.
    await visit(alone);
    expect(row()).toBe('Complete object See what it takes');
    expect(await menu()).toContain('One complete object');
  });

  it('is one click away from the cost of a file', async () => {
    await visit({ files: [...FILES].reverse(), role: 'viewer' });
    // A mesh costs nothing: only the menu leads there.
    expect(row()).toBeUndefined();
    await page.findAll('.list button').find((one) => one.text().includes('base.gcode'))?.trigger('click');
    await flushPromises();
    // What it costs, and not what it sells for.
    expect(row()).toBe('Cost of a complete object€4.50 See what it takes');
    await click('See what it takes');
    expect(list()).toBeDefined();
  });

  it('is told by its time and its weight, while nothing works costs out', async () => {
    await visit({ complete: { ...COMPLETE, total: null, price: null, currency: null } });
    expect(row()).toBe('Complete object13 h 00 min, 206 g See what it takes');
  });

  it('is empty until there is something to print or to buy', async () => {
    await start({ files: [], hardware: [], complete: EMPTY });
    expect(lines()).toEqual([]);
    expect(list()?.text()).toContain('Screws, inserts, magnets');
    expect(list()?.text()).toContain('Add hardware');
  });

  it('shows everything and changes nothing for someone who can only look', async () => {
    await start({ role: 'viewer' });
    expect(lines()).toHaveLength(7);
    expect(list()?.findAll('button').map((one) => one.attributes('aria-label') ?? one.text())).toEqual(['Close']);
  });

  it('proposes what was typed for another project, with its price', async () => {
    const requests = await start({}, {
      'GET /hardware': [{ name: 'Bearing 608', price: 1.2 }, { name: 'Glue', price: null }], 'POST /projects/p1/hardware': SCREW,
    });
    await click('Add hardware');
    expect(dialog().findAll('option').map((one) => one.attributes('value'))).toEqual(['Bearing 608', 'Glue']);
    await field('Name').setValue('Bearing 608');
    expect(field('Price of one, in EUR').element.value).toBe('1.2');
    // A price that someone typed stays.
    await field('Price of one, in EUR').setValue('0.9');
    await field('Name').setValue('Glue');
    await field('Name').setValue('Bearing 608');
    await field('Quantity').setValue('2');
    await save();
    expect(requests.find(({ route }) => route === 'POST /projects/p1/hardware')?.body).toEqual({ name: 'Bearing 608', quantity: 2, price: 0.9 });
    // Back to the list.
    expect(dialog().element).toBe(list()?.element);
  });

  it('can be typed without that help', async () => {
    const requests = await start({}, { 'GET /hardware': fail(500, 'internal'), 'POST /projects/p1/hardware': SCREW });
    await click('Add hardware');
    await field('Name').setValue('Glue');
    await save();
    expect(requests.find(({ route }) => route === 'POST /projects/p1/hardware')?.body).toEqual({ name: 'Glue', quantity: 1, price: null });
  });

  it('is corrected, and a refusal is said', async () => {
    let refused = true;
    const requests = await start({}, { 'PUT /projects/p1/hardware/h1': () => (refused ? fail(503, 'library_unavailable') : SCREW) });
    await click('Change: M3 screw');
    expect([field('Name'), field('Quantity'), field('Price of one, in EUR')].map(({ element }) => element.value)).toEqual(['M3 screw', '8', '0.05']);
    await field('Price of one, in EUR').setValue('');
    await save();
    expect(dialog().find('[role="alert"]').exists()).toBe(true);
    refused = false;
    await save();
    expect(requests.filter(({ route }) => route.startsWith('PUT')).at(-1)?.body).toEqual({ name: 'M3 screw', quantity: 8, price: null });
    // Back to the list.
    expect(dialog().element).toBe(list()?.element);
  });

  it('loses a line after a question', async () => {
    const requests = await start({}, { 'DELETE /projects/p1/hardware/h1': undefined });
    await click('Change: M3 screw');
    await agree(requests, () => click('Delete', dialog()), 'Delete M3 screw?', 'Delete');
    expect(requests.some(({ route }) => route === 'DELETE /projects/p1/hardware/h1')).toBe(true);
  });

  it('changes how many of a file it takes', async () => {
    const requests = await start({}, { 'PATCH /projects/p1/files/arm.gcode': FILES[0] });
    await click('Change: arm.gcode');
    expect(field('For one complete object').element.value).toBe('4');
    await field('For one complete object').setValue('6');
    await save();
    expect(requests.find(({ route }) => route.startsWith('PATCH'))?.body).toEqual({ quantity: 6 });
    expect(dialog().element).toBe(list()?.element);
  });

  it('takes a file back that someone took out', async () => {
    const requests = await start({}, { 'PATCH /projects/p1/files/trial.gcode': FILES[2] });
    await click('Change: trial.gcode');
    expect(field('For one complete object').element.value).toBe('0');
    await field('For one complete object').setValue('1');
    await save();
    expect(requests.find(({ route }) => route === 'PATCH /projects/p1/files/trial.gcode')?.body).toEqual({ quantity: 1 });
  });

  it('is also set with the rest of a file, unless it is not printed', async () => {
    const requests = await visit({}, { 'PATCH /projects/p1/files/arm.gcode': FILES[0] });
    await choose('Change the file', 'Actions on arm.gcode');
    expect(field('For one complete object').element.value).toBe('4');
    const role = dialog().get<HTMLSelectElement>('select');
    await role.setValue('source');
    expect(dialog().findAll('label').map((one) => one.text())).toEqual(['Name', 'Role']);
    await save();
    expect(requests.find(({ route }) => route.startsWith('PATCH'))?.body).toEqual({ name: 'arm.gcode', role: 'source', quantity: 1 });
  });
});
