import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { describe, expect, it, vi } from 'vitest';

import type { Article, Articles, Cost, Project, ProjectFile, Version } from '@/api/client';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import ProjectView from '@/views/project/ProjectView.vue';

import { agree, EMPTY, fail, NOBODY, open, serve, signedIn, TAKEN } from './server';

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
const file = (name: string, role: ProjectFile['role'], quantity: number, yields = 1, versions = [VERSION]): ProjectFile => ({
  id: name, name, role, color: null, cleaned: true, good: null, quantity, yields, versions,
});
const counted = (name: string, seconds: number, grams: number, total: number | null) => ({ file_id: name, number: 1, seconds, grams, total });
const SCREW = { id: 'h1', article_id: 'screw', name: 'M3 screw', quantity: 8, price: 0.05, reference: 'DIN 912', link: 'https://www.screws.example/m3' };
const MAGNET = { id: 'h2', article_id: 'magnet', name: 'Magnet', quantity: 2, price: null, reference: '', link: '' };
const article = (id: string, name: string, more: Partial<Article> = {}): Article => ({
  id, name, category_id: null, reference: '', link: '', price: null, pack: 1, each: null, uses: [], elsewhere: 0, ...more,
});
const BEARING = article('bearing', 'Bearing 608', { price: 1.2, each: 1.2 });
const ARTICLES: Articles = {
  articles: [article('screw', 'M3 screw', { price: 5, pack: 100, each: 0.05, uses: [{ project_id: 'p1', project: 'Lamp', quantity: 8 }] }), article('magnet', 'Magnet'), BEARING],
  categories: [], currency: 'EUR',
};
const FILES = [file('arm.gcode', 'sliced', 4), file('base.gcode', 'sliced', 1), file('trial.gcode', 'sliced', 0), file('arm.stl', 'mesh', 1)];
const COMPLETE = {
  files: [counted('arm.gcode', 37440, 164.8, 3.28), counted('base.gcode', 9360, 41.2, 0.82)],
  hardware: 0.4, total: 4.5, price: 9, currency: 'EUR',
};

async function visit(more: Partial<Project> = {}, routes: Parameters<typeof serve>[0] = {}) {
  const project: Project = {
    id: 'p1', title: 'Lamp', description: '', status: 'active', role: 'owner', tags: [], cover: null, folder: 'lamp', ...NOBODY, size: TAKEN,
    created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z', files: FILES, notes: [], photos: [], links: [], prints: [],
    hardware: [SCREW, MAGNET], complete: COMPLETE, made: null, planned: [], members: [{ user_id: 'owner-id', username: 'owner', role: 'owner' }], ...more,
  };
  const requests = serve({ 'GET /projects/p1': project, 'GET /articles': ARTICLES, ...routes });
  setActivePinia(createPinia());
  useSession().apply(signedIn());
  await router.push('/projects/p1');
  await open(ProjectView);
  return requests;
}
/** Its part of the page. A test may open the page twice. */
const list = () => page.findAll('#complete').at(-1);
const closed = () => page.find('[role="dialog"]').exists() === false;
const lines = () => list()?.findAll('li').map((line) => line.findAll('.times, .text > *, .amount').map((one) => one.text()).filter(Boolean).join(' | '));

async function click(label: string, where: Pick<DOMWrapper<Element>, 'findAll'> = page): Promise<void> {
  const button = where.findAll('button').find((one) => (one.attributes('aria-label') ?? one.text()) === label);
  if (!button) throw new Error(`no button "${label}"`);
  await button.trigger('click');
  await flushPromises();
}
async function choose(label: string, of: string): Promise<void> {
  await page.get(`[aria-label="${of}"]`).trigger('keydown', { key: 'Enter' });
  await flushPromises();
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
/** In the window that adds articles */
const drawer = (name: string) => {
  const found = dialog().findAll('.drawer').find((one) => one.get('.visually-hidden').text() === name);
  if (!found) throw new Error(`no drawer "${name}"`);
  return found;
};
const many = (name: string, what = 'How many') => drawer(name).get<HTMLInputElement>(`[aria-label="${what}: ${name}"]`);
const bar = () => dialog().get('.bar').text();
/** The answers of what a file is to an object: the chosen one, its number and what it means. */
const answer = () => {
  const chosen = dialog().findAll<HTMLInputElement>('[type="radio"]').find(({ element }) => element.checked);
  const line = dialog().findAll('.answer').find((one) => one.element.contains(chosen?.element ?? null));
  return [line?.get('label').text(), line?.find<HTMLInputElement>('[type="number"]').exists() && line.get<HTMLInputElement>('[type="number"]').element.value, dialog().get('.hints > [aria-hidden="false"]').text()].filter(Boolean).join(' | ');
};
const reply = (value: string) => dialog().get(`[type="radio"][value="${value}"]`).setValue();
const save = async () => {
  await dialog().get('form').trigger('submit');
  await flushPromises();
};

describe('a complete object', () => {
  it('lists what is printed, then what is bought, and adds it up', async () => {
    await visit();
    expect(lines()).toEqual([
      '4 x | arm.gcode | 10 h 24 min, 165 g | €3.28',
      '1 x | base.gcode | 2 h 36 min, 41 g | €0.82',
      '0 x | trial.gcode | Not counted',
      '8 x | M3 screw | €0.05 each, ref. DIN 912, screws.example | €0.40',
      '2 x | Magnet | No price',
      'Total | 13 h 00 min, 206 g | €4.50',
      '€9.00',
    ]);
    expect(list()?.text()).toContain('Selling price');
    // In the list of the files, only what is not simply one says it.
    const labels = page.findAll('.list li').map((one) => one.findAll('.label').slice(1).map((label) => label.text()));
    expect(labels).toEqual([['4 x'], [], ['Not counted'], []]);
  });

  it('says what the cost of a file is made of, and what one print of it costs', async () => {
    const cost: Cost = { total: 0.82, currency: 'EUR', parts: { filament: 0.82 }, basis: { grams: 41.2, seconds: 9360, filament_price: 20 }, sale: null, filaments: [] };
    const versions = [{ ...VERSION, cost }];
    await visit({
      role: 'viewer', hardware: [],
      files: [file('arm.gcode', 'sliced', 4, 1, versions), file('clip.gcode', 'sliced', 1, 10, versions), file('base.gcode', 'sliced', 1, 1, versions)],
      complete: { ...COMPLETE, files: [...COMPLETE.files, counted('clip.gcode', 936, 4.1, 0.08)] },
    });
    expect(lines()?.slice(0, 3)).toEqual([
      '4 x | arm.gcode | 10 h 24 min, 165 g, €0.82 each | €3.28',
      '1 x | base.gcode | 2 h 36 min, 41 g | €0.82',
      '1 x | clip.gcode | 16 min, 4 g. One print makes 10. | €0.08',
    ]);
    await click('€3.28: arm.gcode, v1', list());
    expect(dialog().text()).toContain('arm.gcode, v1: 41 g, 2 h 36 min');
    expect(dialog().findAll('dl > div').map((one) => one.get('.amount').text())).toEqual(['€0.82', '€0.82']);
  });

  it('says how many, without a word of money, while nothing works costs out', async () => {
    const free = { ...COMPLETE, files: COMPLETE.files.map((one) => ({ ...one, total: null })), total: null, price: null, currency: null };
    await visit({ complete: free }, { 'GET /articles': { ...ARTICLES, currency: null } });
    expect(lines()).toEqual([
      '4 x | arm.gcode | 10 h 24 min, 165 g', '1 x | base.gcode | 2 h 36 min, 41 g', '0 x | trial.gcode | Not counted', '8 x | M3 screw | ref. DIN 912, screws.example', '2 x | Magnet', 'Total | 13 h 00 min, 206 g',
    ]);
    await click('Add supplies');
    await click('One more: Magnet', dialog());
    expect(dialog().text()).not.toMatch(/€|price/i);
    await click('New item', dialog());
    expect(dialog().findAll('label:not(fieldset *)').map((one) => one.text())).toEqual(['Size', 'Detail, optional', 'Reference', 'Link']);
  });

  it('is only an invitation while a single print makes it all', async () => {
    await visit({ files: [file('arm.gcode', 'sliced', 1)], hardware: [], complete: { ...COMPLETE, files: [counted('arm.gcode', 9360, 41.2, 0.82)], hardware: null } });
    expect(list()?.text()).toContain('Screws, inserts, magnets');
    // Nothing to add up.
    expect(lines()).toEqual(['1 x | arm.gcode | 2 h 36 min, 41 g | €0.82']);
  });

  it('is not there for someone who can only look, when there is nothing to see', async () => {
    const alone = { files: [file('arm.gcode', 'sliced', 1)], hardware: [], complete: { ...COMPLETE, files: [counted('arm.gcode', 9360, 41.2, 0.82)] } };
    await visit({ role: 'viewer', ...alone });
    expect(row()).toBeUndefined();
    expect(list()).toBeUndefined();
    // Someone who can add screws needs a place for them.
    await visit(alone);
    expect(row()).toBe('Complete object See what it takes');
    expect(list()?.get('h2').text()).toBe('Parts list');
  });

  it('stands between the photos and the links', async () => {
    await visit();
    const titles = page.findAll('.sections h2').map((one) => one.text());
    expect(titles.slice(titles.indexOf('Photos'))).toEqual(['Photos', 'Parts list', 'Links']);
  });

  it('is one click away from the cost of a file', async () => {
    const look = vi.fn();
    Element.prototype.scrollIntoView = look;
    await visit({ files: [...FILES].reverse(), role: 'viewer' });
    // A mesh costs nothing, and has no reason to lead there.
    expect(row()).toBeUndefined();
    await page.findAll('.list button').find((one) => one.text().includes('base.gcode'))?.trigger('click');
    await flushPromises();
    // What it costs, and not what it sells for.
    expect(row()).toBe('Cost of a complete object€4.50 See what it takes');
    look.mockClear();
    await click('See what it takes');
    expect(document.activeElement).toBe(list()?.element);
    expect(look).toHaveBeenCalledOnce();
  });

  it('is told by its time and its weight, while nothing works costs out', async () => {
    await visit({ complete: { ...COMPLETE, total: null, price: null, currency: null } });
    expect(row()).toBe('Complete object13 h 00 min, 206 g See what it takes');
  });

  it('is empty until there is something to print or to buy', async () => {
    await visit({ files: [], hardware: [], complete: EMPTY });
    expect(lines()).toEqual([]);
    expect(list()?.text()).toContain('Screws, inserts, magnets');
    expect(list()?.text()).toContain('Add supplies');
  });

  it('shows everything and changes nothing for someone who can only look', async () => {
    await visit({ role: 'viewer' });
    expect(lines()).toHaveLength(7);
    expect(list()?.findAll('button').map((one) => one.attributes('aria-label') ?? one.text())).toEqual([]);
  });

  it('takes several articles of the list in one go', async () => {
    const requests = await visit({}, { 'POST /projects/p1/articles': [] });
    await click('Add supplies');
    expect(dialog().text()).toContain('Nothing chosen');
    // What is there already is said, and what is chosen comes on top of it.
    expect(drawer('M3 screw').text()).toContain('8 in the project');
    expect(drawer('Bearing 608').text()).not.toContain('in the project');
    await click('One more: M3 screw', dialog());
    await click('One more: M3 screw', dialog());
    await click('One more: Magnet', dialog());
    expect(bar()).toContain('2 items');
    expect(bar()).toContain('€0.10 for each object, 1 without a price');
    await many('M3 screw').setValue('4');
    await many('Magnet').setValue('many');
    expect(many('Magnet').element.value).toBe('1');
    await many('Bearing 608', 'One more').trigger('click');
    // Gone with its number, and the keyboard goes on from the button that stays.
    await click('One less: Bearing 608', dialog());
    expect(document.activeElement?.getAttribute('aria-label')).toBe('One more: Bearing 608');
    await click('Add to the project', dialog());
    expect(requests.find(({ route }) => route === 'POST /projects/p1/articles')?.body).toEqual([
      { article_id: 'screw', quantity: 4 }, { article_id: 'magnet', quantity: 1 },
    ]);
    expect(closed()).toBe(true);
    // The page reads the project again.
    expect(requests.at(-1)?.route).toBe('GET /projects/p1');
  });

  it('says a price of less than a cent, and a number that is not too large', async () => {
    await visit({}, { 'GET /articles': { ...ARTICLES, articles: [{ ...ARTICLES.articles[0], price: 0.4, pack: 100, each: 0.004 }] } });
    await click('Add supplies');
    await click('One more: M3 screw', dialog());
    expect(bar()).toContain('€0.004 for each object');
    await many('M3 screw').setValue('99999');
    expect(many('M3 screw').element.value).toBe('9999');
    await many('M3 screw').setValue('0');
    expect(bar()).toContain('Nothing chosen');
  });

  it('describes one that is not on the list yet, and takes it', async () => {
    const nut = { ...BEARING, id: 'nut', name: 'Nut M3' };
    let known = ARTICLES;
    const requests = await visit({}, { 'GET /articles': () => known, 'POST /articles': nut, 'POST /projects/p1/articles': fail(503, 'library_unavailable') });
    await click('Add supplies');
    await dialog().get('[type="search"]').setValue('m3 SCREW');
    // It is there already, however it is written.
    expect(dialog().findAll('button').map((one) => one.text())).toContain('New item');
    await dialog().get('[type="search"]').setValue('Nut M3');
    expect(dialog().text()).toContain('No item matches.');
    await click('Create "Nut M3"', dialog());
    expect(field('Name').element.value).toBe('Nut M3');
    known = { ...ARTICLES, articles: [...ARTICLES.articles, nut] };
    await save();
    // Back to the first window, with one of it.
    expect(dialog().get('h2').text()).toBe('Add supplies');
    expect(many('Nut M3').element.value).toBe('1');
    await click('Add to the project', dialog());
    expect(dialog().find('.bar [role="alert"]').exists()).toBe(true);
    expect(requests.at(-1)?.body).toEqual([{ article_id: 'nut', quantity: 1 }]);
  });

  it('corrects an article from the drawer, and the page follows when the object takes it', async () => {
    let known = ARTICLES;
    const requests = await visit({}, { 'GET /articles': () => known, 'PUT /articles/screw': ARTICLES.articles[0], 'PUT /articles/bearing': BEARING, 'DELETE /articles/bearing': undefined });
    const reads = () => requests.filter(({ route }) => route === 'GET /projects/p1').length;
    await click('Add supplies');
    await click('One more: Bearing 608');
    await click('Change: M3 screw', dialog());
    expect(dialog().get('h2').text()).toBe('Change the item');
    const before = reads();
    await save();
    expect(reads()).toBe(before + 1);
    // Correcting one does not take it, and what was chosen stays.
    expect(dialog().text()).toContain('1 item');
    expect(page.findAll('.stepper.taken')).toHaveLength(1);
    // The object takes no bearing: there is nothing to read again.
    await click('Change: Bearing 608', dialog());
    await save();
    expect(reads()).toBe(before + 1);
    // One that goes is not chosen any more.
    await click('Change: Bearing 608', dialog());
    known = { ...ARTICLES, articles: ARTICLES.articles.filter(({ id }) => id !== 'bearing') };
    await click('Delete', dialog());
    await click('Delete', dialog());
    expect(dialog().get('h2').text()).toBe('Add supplies');
    expect(dialog().text()).toContain('Nothing chosen');
  });

  it('leads to the list of all the articles, until something is chosen', async () => {
    await visit();
    await click('Add supplies');
    const way = () => dialog().findAll('a').filter((one) => one.text() === 'Manage supplies');
    expect(way().map((one) => one.attributes('href'))).toEqual(['/projects/articles']);
    // Leaving would forget it.
    await click('One more: Magnet');
    expect(way()).toEqual([]);
  });

  it('starts the list when there is none, and says when it cannot be read', async () => {
    await visit({}, { 'GET /articles': { articles: [], categories: [], currency: 'EUR' } });
    await click('Add supplies');
    expect(dialog().text()).toContain('describe each of them once');
    expect(dialog().text()).not.toContain('No item matches.');
    await click('Close', dialog());
    await visit({}, { 'GET /articles': fail(503, 'unavailable') });
    await list()?.findAll('button').find((one) => one.text() === 'Add supplies')?.trigger('click');
    await flushPromises();
    expect(dialog().get('[role="alert"]').text()).toContain('Try again');
  });

  it('changes how many of an article it takes, and a refusal is said', async () => {
    let refused = true;
    const requests = await visit({}, { 'PATCH /projects/p1/hardware/h1': () => (refused ? fail(503, 'library_unavailable') : SCREW) });
    await click('Change: M3 screw');
    expect(dialog().get('h2').text()).toBe('M3 screw');
    expect(field('Number for one object').element.value).toBe('8');
    await field('Number for one object').setValue('6');
    await save();
    expect(dialog().find('[role="alert"]').exists()).toBe(true);
    refused = false;
    await save();
    expect(requests.filter(({ route }) => route.startsWith('PATCH')).at(-1)?.body).toEqual({ quantity: 6 });
    expect(closed()).toBe(true);
  });

  it('leads to the article itself, which is the same for every project', async () => {
    const requests = await visit({}, { 'PUT /articles/screw': ARTICLES.articles[0] });
    await click('Change: M3 screw');
    await field('Number for one object').setValue('6');
    await click('Change the item', dialog());
    expect(dialog().get('h2').text()).toBe('Change the item');
    expect(field('Name').element.value).toBe('M3 screw');
    await field('Reference').setValue('ISO 4762');
    await save();
    expect(requests.find(({ route }) => route === 'PUT /articles/screw')?.body).toMatchObject({ reference: 'ISO 4762', price: 5, pack: 100 });
    // The window under it kept what was typed.
    expect(dialog().get('h2').text()).toBe('M3 screw');
    expect(field('Number for one object').element.value).toBe('6');
  });

  it('loses a line after a question', async () => {
    const requests = await visit({}, { 'DELETE /projects/p1/hardware/h1': undefined });
    await click('Change: M3 screw');
    await agree(requests, () => click('Remove', dialog()), 'Remove M3 screw?', 'Remove');
    expect(requests.some(({ route }) => route === 'DELETE /projects/p1/hardware/h1')).toBe(true);
  });

  it('changes how many of a file it takes', async () => {
    const requests = await visit({}, { 'PATCH /projects/p1/files/arm.gcode': FILES[0] });
    await click('Change: arm.gcode');
    expect(answer()).toBe('It takes several prints | 4 | How many prints for a single object.');
    await field('Number of prints').setValue('6');
    await save();
    expect(requests.find(({ route }) => route.startsWith('PATCH'))?.body).toEqual({ quantity: 6, yields: 1 });
    expect(closed()).toBe(true);
    // What was not kept is forgotten.
    await click('Change: arm.gcode');
    await reply('none');
    expect(answer()).toBe('It is not a part of it | A test, or the same thing for another printer.');
    await click('Close', dialog());
    await click('Change: arm.gcode');
    expect(answer()).toContain('It takes several prints | 4');
  });

  it.each([
    ['names', 'objects', 21],
    ['outlines', 'pieces', 21],
  ])('may be one of those that a print makes at once, known by their %s', async (_, told, length) => {
    const moons21 = Array.from({ length }, (_, at) => (told === 'objects' ? `moon ${at}` : { label: `M${at}`, name: 'moon', grams: 2, outline: [] }));
    const plate = { number: 1, name: '', seconds: 9600, grams: 53, layers: 40, objects: [], picture: false, pieces: [], filaments: [], [told]: moons21 };
    const versions = [{ ...VERSION, details: { plates: [plate] } as unknown as Version['details'] }];
    const moons = file('moons.gcode', 'sliced', 1, 1, versions);
    const requests = await visit({ files: [moons], hardware: [], complete: { ...COMPLETE, files: [counted('moons.gcode', 9600, 53, 1.98)] } }, { 'PATCH /projects/p1/files/moons.gcode': moons });
    await click('Change: moons.gcode');
    expect(answer()).toBe('It takes one print | A single one, even if the plate holds several parts of the object.');
    await reply('makes');
    // As many as on the plate, until someone says otherwise.
    expect(answer()).toBe('One print makes several | 21 | How many objects are on the plate when all goes well.');
    await save();
    expect(requests.find(({ route }) => route.startsWith('PATCH'))?.body).toEqual({ quantity: 1, yields: 21 });
  });

  it('takes its share of a print that makes several', async () => {
    const complete = { files: [counted('moons.gcode', 457, 2.52, 0.09)], hardware: null, total: 0.09, price: null, currency: 'EUR' };
    await visit({ files: [file('moons.gcode', 'sliced', 1, 21)], hardware: [], complete });
    // A single line is its own total.
    expect(lines()).toEqual(['1 x | moons.gcode | 8 min, 3 g. One print makes 21. | €0.09']);
    expect(page.findAll('.list li .label').map((one) => one.text())).toContain('makes 21');
    expect(row()).toBe('Cost of a complete object€0.09 See what it takes');
    await click('Change: moons.gcode');
    expect(answer()).toContain('One print makes several | 21');
  });

  it('takes a file back that someone took out', async () => {
    const requests = await visit({}, { 'PATCH /projects/p1/files/trial.gcode': FILES[2] });
    await click('Change: trial.gcode');
    expect(answer()).toContain('It is not a part of it');
    await reply('several');
    expect(field('Number of prints').element.value).toBe('2');
    await reply('one');
    await save();
    expect(requests.find(({ route }) => route === 'PATCH /projects/p1/files/trial.gcode')?.body).toEqual({ quantity: 1, yields: 1 });
  });

  it('is also set with the rest of a file, unless it is not printed', async () => {
    const requests = await visit({}, { 'PATCH /projects/p1/files/arm.gcode': FILES[0] });
    await choose('Change the file', 'Actions on arm.gcode');
    expect(answer()).toContain('It takes several prints | 4');
    const role = dialog().get<HTMLSelectElement>('select');
    await role.setValue('source');
    expect(dialog().findAll('label').map((one) => one.text())).toEqual(['Name', 'Role']);
    await save();
    expect(requests.find(({ route }) => route.startsWith('PATCH'))?.body).toEqual({ name: 'arm.gcode', role: 'source', quantity: 1, yields: 1 });
  });
});
