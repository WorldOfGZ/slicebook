import { config, DOMWrapper, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it } from 'vitest';
import { createI18n } from 'vue-i18n';

import type { Account, Article, ArticleCategory, Articles, ArticleShape } from '@/api/client';
import { finds, isSame, labelOf, rowsOf, shopOf, wordOf } from '@/articles';
import { draw, guess, isSized, LAYERS, SHAPES, SIZES } from '@/drawings';
import en from '@/locales/en.json';
import fr from '@/locales/fr.json';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import LibraryView from '@/views/LibraryView.vue';

import { agree, fail, open, serve, signedIn } from './server';

const SCREWS: ArticleCategory = { id: 'screws', name: 'Screws', shape: 'screw' };
const MAGNETS: ArticleCategory = { id: 'magnets', name: 'Magnets', shape: 'disc' };
const article = (id: string, more: Partial<Article> = {}): Article => ({
  id, name: id, category_id: null, reference: '', link: '', price: null, pack: 1, each: null, uses: [], elsewhere: 0, ...more,
});
const M12 = article('m12', {
  name: 'M3 x 12 screw', category_id: 'screws', reference: 'DIN 912', link: 'https://www.screws.example/m3', price: 6, pack: 100, each: 0.06,
  uses: [{ project_id: 'p1', project: 'Camera mount', quantity: 4 }, { project_id: 'p2', project: 'Hook', quantity: 2 }], elsewhere: 1,
});
const M8 = article('m8', { name: 'M3 x 8 screw', category_id: 'screws', price: 3.5, pack: 100, each: 0.035 });
const MAGNET = article('magnet', { name: 'Magnet 6 x 3 mm', category_id: 'magnets', price: 0.12, each: 0.12 });
const FOOT = article('foot', { name: 'Rubber foot', uses: [{ project_id: 'p1', project: 'Camera mount', quantity: 4 }] });
const LIST: Articles = { articles: [M12, M8, MAGNET, FOOT], categories: [SCREWS, MAGNETS], currency: 'EUR' };

describe('the names of articles', () => {
  it.each([
    ['Vis M3 x 12', 'Vis', 'M3 x 12', ''],
    ['M3 x 12 screw', 'Screws', 'M3 x 12', ''],
    ['Vis M4 \u00d7 16 à tête cylindrique', 'vis', 'M4 \u00d7 16', 'à tête cylindrique'],
    ['Insert M4, Ø 6,3 \u00d7 7 mm', 'Inserts', 'M4', 'Ø 6,3 \u00d7 7 mm'],
    ['Ecrou M4 standard', 'Écrous', 'M4', 'standard'],
    ['Vis à bois 4 x 40 mm', 'Vis à bois', '4 x 40 mm', ''],
    ['Bar magnet 10 x 5 x 2 mm', 'Magnets', '10 x 5 x 2 mm', 'Bar magnet'],
    // Nothing would be left, or it is not what the row says.
    ['Magnet', 'Magnets', 'Magnet', ''],
    ['Rubber foot', '', 'Rubber foot', ''],
    ['Board ESP32', 'Electronics', 'Board ESP32', ''],
    ['Bearing 608-2RS', 'Bearings', '608-2RS', ''],
  ])('say the size of "%s" in large under %s', (name, category, label, detail) => {
    expect(labelOf(name, category)).toEqual({ label, detail });
  });

  it.each([
    // The word that people have for one of them, in the place where they put it
    ['Boulons', ['Vis M3', 'Boulon M6 x 20'], 'Boulon'],
    ['Screws', ['M3 x 12 screw'], 'screw'],
    ['Vis à bois', ['Vis à bois 4 x 40 mm'], 'Vis à bois'],
    ['Screws', ['Screws', 'M3 x 12'], ''],
    ['Screws', [], ''],
  ])('say what one of the %s is called, from %j', (category, names, word) => {
    expect(wordOf(category, names)).toBe(word);
  });

  it('are the same for people as for the server', () => {
    expect(isSame('Écrou M4 x 8', 'ecrou m4x8')).toBe(true);
    expect(isSame('M4 \u00d7 8', 'M4 x 8')).toBe(true);
    expect(isSame('M4 x 8', 'M4 x 80')).toBe(false);
  });

  it('are found by their reference and their category too, whatever the spaces', () => {
    const found = (query: string) => LIST.articles.filter((one) => finds(query, one, LIST.categories.find(({ id }) => id === one.category_id))).map(({ id }) => id);
    expect(found('')).toHaveLength(4);
    expect(found('m3x12')).toEqual(['m12']);
    expect(found('M3 \u00d7 8')).toEqual(['m8']);
    expect(found('din')).toEqual(['m12']);
    expect(found('magnets')).toEqual(['magnet']);
    expect(found('screws 8')).toEqual(['m8']);
    expect(found('washer')).toEqual([]);
  });

  it('are in the order in which people count', () => {
    const articles = ['M10', 'M3', 'M2.5'].map((name) => article(name, { category_id: 'screws' }));
    const rows = rowsOf([FOOT, ...articles, MAGNET], [SCREWS, MAGNETS, { id: 'none', name: 'Empty', shape: 'box' }], 'en');
    expect(rows.map(({ category, articles: own }) => [category?.name, own.map(({ name }) => name)])).toEqual([
      ['Magnets', ['Magnet 6 x 3 mm']], ['Screws', ['M2.5', 'M3', 'M10']], [undefined, ['Rubber foot']],
    ]);
  });

  it('come with a shop that has a short name', () => {
    expect(shopOf('https://www.screws.example/m3?size=12')).toBe('screws.example');
    expect(shopOf('')).toBe('');
  });
});

describe('the drawing of an article', () => {
  it.each(SHAPES)('stays in its drawer: %s', (shape) => {
    for (const name of [undefined, '', 'M3', 'M2,5 x 6', '6 x 3 mm', 'M80 x 900', '500 x 500', '0 x 0', 'M0']) {
      const drawing = draw(shape, name);
      const paths = Object.values(drawing).join('');
      expect(Object.keys(drawing).every((layer) => (LAYERS as readonly string[]).includes(layer))).toBe(true);
      expect(paths).toMatch(/^M/);
      expect(paths, name).not.toMatch(/NaN|Infinity|undefined|e-/);
      // Where each part starts
      for (const [, x, y] of paths.matchAll(/M(-?[\d.]+) (-?[\d.]+)/g)) {
        expect(Number(x), name).toBeGreaterThanOrEqual(-1);
        expect(Number(x), name).toBeLessThanOrEqual(32);
        expect(Number(y), name).toBeGreaterThanOrEqual(-0.5);
        expect(Number(y), name).toBeLessThanOrEqual(16);
      }
    }
  });

  it('follows the size that the name gives', () => {
    expect(draw('screw', 'M3 x 12')).not.toEqual(draw('screw', 'M3 x 8'));
    expect(draw('screw', 'M3 x 12')).toEqual(draw('screw', 'Vis M3\u00d712 inox'));
    expect(draw('screw', 'M2,5 x 8')).toEqual(draw('screw', 'M2.5 x 8'));
    // A thread and a length, or the size of the insert itself
    expect(draw('insert', 'M3 x 5,7')).not.toEqual(draw('insert', '3 x 5,7'));
  });

  it('shows the sizes that are proposed at their own size, and all different', () => {
    for (const [shape, sizes] of Object.entries(SIZES) as [ArticleShape, readonly string[]][]) {
      expect(new Set(sizes).size).toBe(sizes.length);
      if (shape !== 'bearing') expect(new Set(sizes.map((size) => JSON.stringify(draw(shape, size)))).size, shape).toBe(sizes.length);
    }
    // Around electronics
    for (const shape of ['screw', 'nut', 'washer', 'insert', 'standoff'] as const) expect(SIZES[shape]?.some((size) => size.startsWith('M2.5')), shape).toBe(true);
  });

  it.each<[ArticleShape, string[]]>([
    ['screw', ['Visserie', '']],
    ['standoff', ['Entretoises', '']],
    ['nut', ['', 'Écrous M4']],
    ['disc', ['Magnets', 'Screw']],
    ['bottle', ['Consumables', 'Glue stick']],
    ['cable', ['Fils']],
    // A filament is not a wire, nor a pincer a pin.
    ['box', ['Filaments', 'Pince']],
  ])('starts with a %s for %j', (shape, texts) => {
    expect(guess(...texts)).toBe(shape);
  });

  it.each([['English', en], ['French', fr]])('is the one of the usual category that it stands for, in %s', (_, { articles }) => {
    expect(Object.keys(articles.usual).sort()).toEqual(SHAPES.filter((shape) => shape !== 'box').sort());
    for (const [shape, name] of Object.entries(articles.usual)) expect(guess(name), name).toBe(shape);
    expect(Object.keys(articles.words).sort()).toEqual(SHAPES.filter(isSized).sort());
    for (const [shape, word] of Object.entries(articles.words)) expect(guess(word), word).toBe(shape);
  });
});

/** Someone who is signed in goes where they want. */
beforeEach(() => {
  setActivePinia(createPinia());
  useSession().apply(signedIn());
});

const page = new DOMWrapper(document.body);
const windows = () => page.findAll('[role="dialog"]');
const dialog = () => {
  const found = windows().at(-1);
  if (!found) throw new Error('no window');
  return found;
};
const named = (label: string, where: Pick<DOMWrapper<Element>, 'findAll'> = page) => {
  const button = where.findAll('button').find((one) => (one.attributes('aria-label') ?? one.text()) === label);
  if (!button) throw new Error(`no button "${label}"`);
  return button;
};
async function click(label: string, where?: Pick<DOMWrapper<Element>, 'findAll'>): Promise<void> {
  await named(label, where).trigger('click');
  await flushPromises();
}
const drawers = () => page.findAll('.drawer');
/** What a drawer says, but for the whole name, which is there for those who listen. */
const drawer = (name: string) => {
  const found = drawers().find((one) => one.get('.visually-hidden').text() === name);
  if (!found) throw new Error(`no drawer "${name}"`);
  return found;
};
const said = (one: DOMWrapper<Element>) => one.findAll('strong, .text > span, .muted, .unpriced').map((part) => part.text()).join(' | ');
const field = (label: string) => {
  const found = dialog().findAll('label').find((one) => one.text() === label);
  if (!found) throw new Error(`no field "${label}"`);
  return dialog().get<HTMLInputElement>(`[id="${found.attributes('for')}"]`);
};
const OTHER = en.articles.other;
const tiles = () => dialog().findAll('fieldset label').map((one) => one.text());
const pick = async (tile: string) => {
  const found = dialog().findAll('fieldset label').find((one) => one.text() === tile);
  if (!found) throw new Error(`no tile "${tile}"`);
  await found.get('input').setValue();
  await flushPromises();
};
const save = async () => {
  await dialog().get('form').trigger('submit');
  await flushPromises();
};

/** The page, on a screen that has room for a card beside the drawers or not. */
async function visit(list: Articles = LIST, { wide = true, routes = {}, account = {} }: { wide?: boolean; routes?: Record<string, unknown>; account?: Partial<Account> } = {}) {
  const requests = serve({ 'GET /articles': list, 'GET /projects': [], 'GET /undrawn-files': [], ...routes });
  window.matchMedia = ((media: string) => ({
    matches: wide && media.includes('width'), media, addEventListener: () => undefined, removeEventListener: () => undefined,
  })) as unknown as typeof window.matchMedia;
  await router.push('/projects/articles');
  const wrapper = await open({ components: { LibraryView }, template: '<LibraryView view="articles" />' }, account);
  return { requests, wrapper };
}

describe('the list of articles', () => {
  it('has a row for each category, and a size in large on each drawer', async () => {
    await visit();
    expect(page.findAll('section h2').map((one) => one.text())).toEqual(['Magnets', 'Screws', 'No category']);
    expect(drawers().map(said)).toEqual(['6 x 3 mm | €0.12', 'M3 x 8 | €0.035', 'M3 x 12 | €0.06', 'Rubber foot | No price']);
    expect(page.find('aside').text()).toContain('4 items');
    expect(page.find('aside').text()).toContain('1 item without a price');
  });

  it('opens a card beside the drawers, and puts it away', async () => {
    await visit();
    await drawer('M3 x 12 screw').trigger('click');
    const card = page.get('aside');
    expect(card.get('h2').text()).toBe('M3 x 12 screw');
    expect(card.text()).toContain('Screws, ref. DIN 912');
    expect(card.text()).toContain('€0.06 each');
    expect(card.text()).toContain('€6.00 for 100');
    expect(card.get('[target="_blank"]').text()).toBe('screws.example');
    // One of the three is a project that this account does not see.
    expect(card.text()).toContain('Used in 3 projects');
    expect(card.findAll('li').map((one) => one.text())).toEqual(['4 xCamera mount', '2 xHook']);
    expect(card.text()).toContain('You cannot see 1 of them.');
    expect(drawer('M3 x 12 screw').attributes('aria-pressed')).toBe('true');
    await drawer('M3 x 12 screw').trigger('click');
    expect(page.get('aside h2').text()).toBe('4 items');
    // From the list of those without a price
    await click('Rubber foot', page.get('aside'));
    expect(page.get('aside').text()).toContain('The cost of its projects leaves it out.');
    await click('Close', page.get('aside'));
    expect(page.get('aside h2').text()).toBe('4 items');
  });

  it('opens it in a window on a smaller screen', async () => {
    await visit(LIST, { wide: false });
    expect(page.find('aside').exists()).toBe(false);
    await drawer('Magnet 6 x 3 mm').trigger('click');
    expect(dialog().get('h2').text()).toBe('Magnet 6 x 3 mm');
    expect(dialog().text()).toContain('No project takes it');
    // Bought one by one, there is no pack to speak of.
    expect(dialog().text()).not.toContain('€0.12 for');
  });

  it('is narrowed while one types', async () => {
    await visit();
    await page.get('[type="search"]').setValue('m3x8');
    expect(drawers().map(said)).toEqual(['M3 x 8 | €0.035']);
    await page.get('[type="search"]').setValue('washer');
    expect(page.get('[role="status"]').text()).toBe('No item matches.');
  });

  it('says nothing of money while nothing works costs out', async () => {
    const { requests } = await visit({ ...LIST, currency: null }, { routes: { 'PUT /articles/m12': M12 } });
    expect(drawers().map(said)).toEqual(['6 x 3 mm', 'M3 x 8', 'M3 x 12', 'Rubber foot']);
    await drawer('M3 x 12 screw').trigger('click');
    expect(page.get('aside').text()).not.toMatch(/€|price/i);
    await click('Change', page.get('aside'));
    expect(dialog().findAll('label').map((one) => one.text())).toEqual(['Name', 'Reference', 'Link']);
    await save();
    // The price that it had is kept.
    expect(requests.find(({ route }) => route === 'PUT /articles/m12')?.body).toMatchObject({ price: 6, pack: 100 });
  });

  it('is an invitation while it is empty', async () => {
    const empty: Articles = { articles: [], categories: [], currency: 'EUR' };
    let list = empty;
    const { requests } = await visit(empty, { routes: { 'GET /articles': () => list, 'POST /articles': FOOT } });
    expect(page.text()).toContain('No supplies yet');
    await click('New item');
    await pick(OTHER);
    await field('Name').setValue('Rubber foot');
    list = { ...empty, articles: [FOOT] };
    await save();
    expect(requests.find(({ route }) => route === 'POST /articles')?.body).toEqual({ name: 'Rubber foot', category: '', shape: 'box', reference: '', link: '', price: null, pack: 1 });
    expect(page.get('aside h2').text()).toBe('Rubber foot');
  });

  it('shows what was just written, unless someone looks for something else already', async () => {
    const search = () => page.get<HTMLInputElement>('input[type="search"]');
    let meanwhile = '';
    const answer = () => {
      if (meanwhile) void search().setValue(meanwhile);
      return LIST;
    };
    await visit(LIST, { routes: { 'GET /articles': answer, 'POST /articles': FOOT } });
    for (const [typed, left] of [['', ''], ['magnet', 'magnet']] as const) {
      await search().setValue('m3');
      await click('New item');
      await pick(OTHER);
      await field('Name').setValue('Rubber foot');
      meanwhile = typed;
      await save();
      expect(search().element.value).toBe(left);
      meanwhile = '';
    }
  });

  it('is only read by those who can only look', async () => {
    await visit(LIST, { account: { role: 'viewer' } });
    await drawer('Rubber foot').trigger('click');
    expect(page.findAll('button').map((one) => one.text())).not.toContain('Change');
    expect(page.text()).not.toContain('New item');
  });

  it('says why it is not there, and tries again', async () => {
    let broken = true;
    await visit(LIST, { routes: { 'GET /articles': () => (broken ? fail(503, 'unavailable') : LIST) } });
    expect(page.text()).toContain('The server is running but its database does not respond.');
    broken = false;
    await click('Try again');
    expect(drawers()).toHaveLength(4);
  });
});

describe('the window of an article', () => {
  it('works out what one costs, and says who else it is for', async () => {
    const { requests } = await visit(LIST, { routes: { 'PUT /articles/m12': { ...M12, price: 8, each: 0.08 } } });
    await drawer('M3 x 12 screw').trigger('click');
    await click('Change', page.get('aside'));
    expect(['Name', 'Reference', 'Link', 'Price paid, in EUR', 'For how many'].map((label) => field(label).element.value)).toEqual([
      'M3 x 12 screw', 'DIN 912', 'https://www.screws.example/m3', '6', '100',
    ]);
    // What is known already takes one line, and what helps to buy it again is in sight.
    expect(dialog().get('.made').text()).toBe('CategoryScrewsChange');
    expect(dialog().get<HTMLDetailsElement>('details').element.open).toBe(true);
    expect(dialog().get('.cost').text()).toContain('€0.06 eachThe cost of 3 projects follows this price.');
    expect(dialog().text()).toContain('Everyone who has an account here sees the supplies and their prices.');
    await field('Price paid, in EUR').setValue('0.8');
    expect(dialog().get('.cost').text()).toContain('€0.008 each');
    await field('Price paid, in EUR').setValue('');
    expect(dialog().get('.cost').text()).not.toContain(' each');
    await field('Price paid, in EUR').setValue('8');
    await save();
    expect(requests.find(({ route }) => route === 'PUT /articles/m12')?.body).toEqual({
      name: 'M3 x 12 screw', category: 'Screws', shape: 'screw', reference: 'DIN 912', link: 'https://www.screws.example/m3', price: 8, pack: 100,
    });
    expect(windows()).toHaveLength(0);
  });

  it('does not speak of others to someone who is alone', async () => {
    await visit();
    useSession().alone = true;
    await click('New item');
    expect(dialog().text()).not.toContain('Everyone who has an account');
  });

  const sizes = () => page.findAll('datalist option').map((one) => one.attributes('value'));
  const called = () => dialog().find('.sized strong');
  const sent = (requests: { route: string; body?: unknown }[]) => requests.filter(({ route }) => route === 'POST /articles').at(-1)?.body;
  const NOTHING: Articles = { articles: [], categories: [], currency: 'EUR' };

  it('asks what it is by its drawing, and makes its name and its category', async () => {
    const { requests } = await visit(NOTHING, { routes: { 'POST /articles': FOOT } });
    await click('New item');
    expect(tiles()).toEqual([
      'Screws', 'Nuts', 'Washers', 'Inserts', 'Standoffs', 'Magnets', 'Bearings', 'Springs', 'Rods', 'Cables', 'Electronics', 'Glues', OTHER,
    ]);
    // The browser does not let it go without one.
    expect(dialog().findAll('fieldset input').every((one) => one.attributes('required') !== undefined)).toBe(true);
    await pick('Standoffs');
    expect(dialog().text()).toContain('Such as M3 x 15.');
    expect(sizes()).toContain('M2.5 x 11');
    expect(called().exists()).toBe(false);
    await field('Size').setValue('M2.5 x 11');
    expect(called().text()).toBe('M2.5 x 11 standoff');
    await field('Detail, optional').setValue('brass');
    expect(called().text()).toBe('M2.5 x 11 brass standoff');
    // It is said again with another one, and nothing that was typed is lost.
    await pick('Screws');
    expect(called().text()).toBe('M2.5 x 11 brass screw');
    await pick('Standoffs');
    await save();
    expect(sent(requests)).toEqual({ name: 'M2.5 x 11 brass standoff', category: 'Standoffs', shape: 'standoff', reference: '', link: '', price: null, pack: 1 });
  });

  it('shows their categories in the place of the usual ones, with their word for it', async () => {
    const bolts: Articles = {
      ...LIST,
      articles: [...LIST.articles, article('nut', { name: 'Hex M4', category_id: 'hex' })],
      categories: [...LIST.categories, { id: 'hex', name: 'Hex', shape: 'nut' }, { id: 'bolts', name: 'Bolts', shape: 'screw' }, { id: 'feet', name: 'Feet', shape: 'box' }],
    };
    const { requests } = await visit(bolts, { routes: { 'POST /articles': FOOT } });
    await click('New item');
    expect(tiles()).toEqual([
      'Bolts', 'Screws', 'Hex', 'Washers', 'Inserts', 'Standoffs', 'Magnets', 'Bearings', 'Springs', 'Rods', 'Cables', 'Electronics', 'Glues', 'Feet', OTHER,
    ]);
    await pick('Hex');
    await field('Size').setValue('M3');
    expect(called().text()).toBe('M3 Hex');
    // What is on the list already is not proposed again.
    await pick('Screws');
    expect(sizes()).toContain('M3 x 10');
    expect(sizes()).not.toContain('M3 x 12');
    // Nothing says yet what one of them is called: they write it.
    await pick('Bolts');
    await field('Name').setValue('Carriage bolt M6 x 40');
    await save();
    expect(sent(requests)).toMatchObject({ name: 'Carriage bolt M6 x 40', category: 'Bolts', shape: 'screw' });
  });

  it('writes the name whole for those who want another one', async () => {
    const { requests } = await visit(NOTHING, { routes: { 'POST /articles': FOOT } });
    await click('New item');
    await pick('Nuts');
    await field('Size').setValue('M3');
    await click('Change: Name', dialog());
    expect(field('Name').element.value).toBe('M3 nut');
    expect(document.activeElement).toBe(field('Name').element);
    await field('Name').setValue('M3 lock nut');
    await save();
    expect(sent(requests)).toMatchObject({ name: 'M3 lock nut', category: 'Nuts', shape: 'nut' });
  });

  it('speaks French as people do, down to the numbers', async () => {
    config.global.plugins = [createI18n({ legacy: false, locale: 'fr', messages: { en, fr } })];
    const { requests } = await visit({ ...NOTHING, articles: [article('i', { name: 'insert m3x5,7' })] }, { routes: { 'POST /articles': FOOT } });
    await click('Nouvel article');
    await pick('Inserts');
    expect(dialog().text()).toContain('Comme M3 x 5,7.');
    expect(sizes()).toContain('M2,5 x 5,7');
    expect(sizes()).not.toContain('M3 x 5,7');
    await pick('Vis');
    await field('Taille').setValue('M2,5 x 8');
    await field('Précision, facultative').setValue('tête fraisée');
    expect(called().text()).toBe('Vis M2,5 x 8 tête fraisée');
    await save();
    expect(sent(requests)).toMatchObject({ name: 'Vis M2,5 x 8 tête fraisée', category: 'Vis', shape: 'screw' });
  });

  it('asks for the whole name of what has no size', async () => {
    await visit(NOTHING);
    await click('New item');
    await pick('Electronics');
    expect(dialog().findAll('.pair label').map((one) => one.text())).toEqual(['Name', 'Price paid, in EUR', 'For how many']);
    expect(dialog().text()).toContain('Such as ESP32 DevKit board.');
  });

  it('makes a category in their own words, with a drawing that they can change', async () => {
    const made = article('ring', { name: 'Ring 20 mm', category_id: 'rings' });
    const after = { ...LIST, articles: [...LIST.articles, made], categories: [...LIST.categories, { id: 'rings', name: 'Sealing washers', shape: 'nut' as const }] };
    let list = LIST;
    const { requests } = await visit(LIST, { routes: { 'GET /articles': () => list, 'POST /articles': made } });
    await page.get('[type="search"]').setValue('magnet');
    await click('New item');
    await pick(OTHER);
    await field('Name').setValue('Ring 20 mm');
    expect(dialog().find('.new').exists()).toBe(false);
    await field('Category, optional').setValue('Sealing washers');
    await flushPromises();
    expect(dialog().get('.new').text()).toContain('Drawing: Washer');
    await click('Change the drawing');
    const drawings = () => dialog().findAll('.new [type="radio"]');
    expect(drawings()).toHaveLength(SHAPES.length);
    expect(dialog().get<HTMLInputElement>('.new [value="washer"]').element.checked).toBe(true);
    await dialog().get('.new [value="nut"]').setValue();
    expect(dialog().get('.new').text()).toContain('Drawing: Nut');
    // One that exists has its drawing already, and the choice is forgotten.
    await field('Category, optional').setValue('screws');
    await flushPromises();
    expect(dialog().find('.new').exists()).toBe(false);
    await field('Category, optional').setValue('Sealing washers');
    await flushPromises();
    expect(dialog().get('.new').text()).toContain('Drawing: Washer');
    await click('Change the drawing');
    await dialog().get('.new [value="nut"]').setValue();
    list = after;
    await save();
    expect(sent(requests)).toMatchObject({ category: 'Sealing washers', shape: 'nut' });
    // What was looked for would hide it.
    expect(page.get<HTMLInputElement>('[type="search"]').element.value).toBe('');
    expect(page.get('aside h2').text()).toBe('Ring 20 mm');
  });

  it('changes the category of an article, or takes it out of one', async () => {
    const { requests } = await visit(LIST, { routes: { 'PUT /articles/m12': M12 } });
    const put = () => requests.filter(({ route }) => route === 'PUT /articles/m12').at(-1)?.body;
    for (const [tile, category, shape] of [['Magnets', 'Magnets', 'disc'], [OTHER, '', 'screw']] as const) {
      await drawer('M3 x 12 screw').trigger('click');
      await click('Change', page.get('aside'));
      await click('Change: Category', dialog());
      expect(dialog().get<HTMLInputElement>('[value="screws"]').element.checked).toBe(true);
      await pick(tile);
      await save();
      // Its name is theirs, whatever it becomes.
      expect(put()).toMatchObject({ name: 'M3 x 12 screw', category, shape });
      await click('Close', page.get('aside'));
    }
  });

  it('keeps what helps to buy it again out of the way, unless it is refused', async () => {
    await visit();
    await click('New item');
    const folded = () => dialog().get<HTMLDetailsElement>('details').element;
    expect(folded().open).toBe(false);
    await field('Link').trigger('invalid');
    expect(folded().open).toBe(true);
    // The page and its window agree on it when it is folded by hand.
    folded().open = false;
    await dialog().get('details').trigger('toggle');
    await field('Link').trigger('invalid');
    expect(folded().open).toBe(true);
  });

  it('says that a name is taken', async () => {
    await visit(LIST, { routes: { 'POST /articles': fail(409, 'article_exists') } });
    await click('New item');
    await pick(OTHER);
    await field('Name').setValue('rubber foot');
    await save();
    expect(dialog().get('[role="alert"]').text()).toBe('An item with this name is already on the list.');
  });

  it('deletes an article after a question, but not one that a project takes', async () => {
    const { requests } = await visit(LIST, { routes: { 'DELETE /articles/magnet': undefined } });
    await drawer('Rubber foot').trigger('click');
    await click('Change', page.get('aside'));
    await click('Delete', dialog());
    expect(windows()).toHaveLength(1);
    expect(dialog().get('[role="alert"]').text()).toContain('A project takes this item.');
    await click('Close', dialog());
    await drawer('Magnet 6 x 3 mm').trigger('click');
    await click('Change', page.get('aside'));
    await agree(requests, () => click('Delete', dialog()), 'No project takes it. This is final.', 'Delete');
    expect(requests.some(({ route }) => route === 'DELETE /articles/magnet')).toBe(true);
    expect(windows()).toHaveLength(0);
    expect(page.get('aside h2').text()).toBe('4 items');
  });
});

describe('the window of a category', () => {
  it('changes its name and its drawing', async () => {
    let taken = true;
    const { requests } = await visit(LIST, { routes: { 'PUT /articles/categories/magnets': () => (taken ? fail(409, 'category_exists') : MAGNETS) } });
    await click('Change: Magnets');
    expect(field('Name').element.value).toBe('Magnets');
    expect(dialog().get<HTMLInputElement>('[value="disc"]').element.checked).toBe(true);
    await field('Name').setValue('Screws');
    await dialog().get('[value="box"]').setValue();
    await save();
    expect(dialog().get('[role="alert"]').text()).toBe('Another category has this name.');
    taken = false;
    await field('Name').setValue('Strong magnets');
    await save();
    expect(requests.filter(({ route }) => route.startsWith('PUT')).at(-1)?.body).toEqual({ name: 'Strong magnets', shape: 'box' });
    expect(windows()).toHaveLength(0);
    expect(requests.at(-1)?.route).toBe('GET /articles');
  });

  it('forgets it, and leaves its articles', async () => {
    const { requests } = await visit(LIST, { routes: { 'DELETE /articles/categories/screws': undefined } });
    await click('Change: Screws');
    await agree(requests, () => click('Delete the category', dialog()), 'Its 2 items stay, without a category.', 'Delete');
    expect(requests.some(({ route }) => route === 'DELETE /articles/categories/screws')).toBe(true);
  });
});

describe('the way to the articles', () => {
  const views = () => page.findAll('header [type="radio"]').map((one) => one.element.parentElement?.textContent);

  it('is beside the projects, before there is any article', async () => {
    serve({ 'GET /projects': [], 'GET /articles': LIST });
    await router.push('/projects');
    const wrapper = await open(LibraryView);
    expect(views()).toEqual(['Projects', 'Supplies']);
    await page.get('header [value="articles"]').setValue();
    await flushPromises();
    expect(router.currentRoute.value.path).toBe('/projects/articles');
    await wrapper.setProps({ view: 'articles' });
    await flushPromises();
    expect(drawers()).toHaveLength(4);
    await page.get('header [value="projects"]').setValue();
    await flushPromises();
    expect(router.currentRoute.value.path).toBe('/projects');
  });

  it('has the main button beside the title, as the projects do', async () => {
    const places = () => ['header', '.tools'].map((where) => page.find(where).findAll('button').filter((one) => one.text() === 'New item').length);
    await visit();
    expect(places()).toEqual([1, 0]);
    await click('New item', page.get('header'));
    expect(dialog().get('h2').text()).toBe('New item');
  });

  it('has it under the title on a phone', async () => {
    await visit(LIST, { wide: false });
    expect(page.get('header').text()).not.toContain('New item');
    expect(page.get('.tools').text()).toContain('New item');
  });

  it('leaves it to the invitation while the list is empty', async () => {
    await visit({ articles: [], categories: [], currency: 'EUR' });
    expect(page.findAll('button').filter((one) => one.text() === 'New item')).toHaveLength(1);
    expect(page.get('header').text()).not.toContain('New item');
  });

  it('does not read the projects of someone who comes for the articles', async () => {
    const { requests } = await visit();
    expect(requests.map(({ route }) => route)).toEqual(['GET /articles']);
  });
});
