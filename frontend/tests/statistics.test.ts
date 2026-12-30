import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { defineComponent, h } from 'vue';
import { RouterView } from 'vue-router';

import type { FilamentUse, SessionState, Spool } from '@/api/client';
import AppNav from '@/components/AppNav.vue';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import SpoolUse from '@/views/filament/SpoolUse.vue';
import { momentsOf, monthsOf, type Period, periodsOf } from '@/views/filament/use';

import { fail, open, serve, signedIn } from './server';

const page = new DOMWrapper(document.body);
const NOW = new Date(2026, 11, 24, 10);
const at = (year: number, month: number) => new Date(year, month - 1, 1).toISOString();
const said = (dates: Date[]) => dates.map((one) => `${one.getFullYear()}-${one.getMonth() + 1}-${one.getDate()}`);

/** What the server says, for the moments that it is asked about. */
function useOf(steps: [when: string, grams: number, lost?: number][], more: Partial<FilamentUse> = {}): FilamentUse {
  const all = steps.map(([start, grams, lost = 0]) => ({ start, grams, lost }));
  const sum = (key: 'grams' | 'lost') => all.reduce((total, one) => total + one[key], 0);
  const total = { grams: sum('grams'), lost: sum('lost') };
  return {
    first: at(2026, 1), prints: 12, silent: 0, total, paid: null, steps: all,
    filaments: [{ name: 'Halden Rust', material: 'PLA', color: '#cf5a2b', look: null, ...total }],
    materials: [{ material: 'PLA', ...total }], ...more,
  };
}
const YEAR = Array.from({ length: 12 }, (_, month): [string, number, number] => [at(2026, month + 1), month === 6 ? 0 : 100 + 10 * month, month === 9 ? 40 : 0]);

beforeEach(() => vi.useFakeTimers({ now: NOW, toFake: ['Date'] }));
afterEach(() => vi.useRealTimers());

describe('the time that is looked at', () => {
  it('goes from a month to the next, or from a year to the next', () => {
    const first = new Date(2024, 4, 3);
    const months = said(momentsOf('months', first, new Date(2027, 1, 10)));
    expect([months.length, months[0], months.at(-1)]).toEqual([13, '2026-3-1', '2027-3-1']);
    const year = said(momentsOf('2025', first, NOW));
    expect([year.length, year[0], year.at(-1)]).toEqual([13, '2025-1-1', '2026-1-1']);
    expect(said(momentsOf('all', first, NOW))).toEqual(['2024-1-1', '2025-1-1', '2026-1-1', '2027-1-1']);
  });

  it('does not ask for more than the server adds up, whatever date someone typed', () => {
    for (const first of [new Date(1800, 0, 1), new Date(-1, 0, 1)]) {
      const all = said(momentsOf('all', first, NOW));
      expect([all.length, all[0], all.at(-1)]).toEqual([121, '1907-1-1', '2027-1-1']);
    }
    // The last twelve months, everything, and each year but this one.
    expect(periodsOf('1800-01-01T00:00:00Z', NOW)).toHaveLength(121);
  });

  it('is only chosen when there is something else to see', () => {
    const of = (first: string | null, now: Date): Period[] => periodsOf(first, now);
    expect(of(null, NOW)).toEqual(['months']);
    // In December, the last twelve months are those of the year.
    expect(of(at(2026, 3), NOW)).toEqual(['months']);
    expect(of(at(2024, 11), NOW)).toEqual(['months', '2025', '2024', 'all']);
    expect(of(at(2026, 12), new Date(2027, 1, 3))).toEqual(['months', '2027', '2026', 'all']);
  });

  it('is shared out over the months that count', () => {
    const over = (first: string, start: string, end: Date) => monthsOf(useOf([[start, 5]], { first }), end, NOW);
    expect(over(at(2025, 1), at(2026, 1), new Date(2027, 0, 1))).toBe(12);
    // Neither those before the first print, nor those to come.
    expect(over(at(2026, 11), at(2026, 1), new Date(2027, 0, 1))).toBe(2);
    expect(monthsOf(useOf([[at(2026, 1), 5]]), new Date(2027, 0, 1), new Date(2026, 3, 2))).toBe(4);
    expect(over(at(2024, 6), at(2024, 1), new Date(2025, 0, 1))).toBe(7);
    // Nothing was asked yet.
    expect(monthsOf({ ...useOf([]), first: null }, new Date(2027, 0, 1), NOW)).toBe(1);
  });
});

describe('the statistics of the filament', () => {
  let spoolsKnown = true;
  beforeEach(() => void (spoolsKnown = true));
  const Page = defineComponent({
    setup() {
      useSession().features = spoolsKnown ? ['filament_source'] : [];
      return () => [h(AppNav), h(RouterView)];
    },
  });
  const start = async (routes: Record<string, unknown>, path = '/filament/statistics', journal: SessionState['journal'] = 'used') => {
    const requests = serve({ 'GET /spools': [], ...routes });
    // The router only opens a page for someone who is signed in.
    setActivePinia(createPinia());
    useSession().apply(signedIn());
    await router.push(path);
    return { wrapper: await open(Page, {}, journal), requests };
  };
  const figures = () => page.findAll('.figures > div').map((one) => [one.get('dt').text(), one.get('strong').text(), one.get('.muted').text()].join(' | '));

  it('says what was used, what it cost and what was lost', async () => {
    const paid = { currency: 'EUR', grams: 1000, price: 22, lost: 0.88 };
    const { requests } = await start({ 'GET /prints/filament': useOf(YEAR, { paid: { ...paid, grams: 1700 }, silent: 1 }) });
    expect(figures()).toEqual([
      'Filament used | 1.7 kg | 1 filament, 1 material',
      'It cost | €22.00 | €12.94 a kilogram on average',
      'Lost | 40 g | 2% of it all, €0.88',
      'On average | 142 g | a month',
    ]);
    expect(page.get('.about').text()).toBe('January to December 2026, 12 prints');
    expect(page.text()).toContain('One does not say its weight');
    // Midnight where the reader lives, and nothing about spools: nobody looks at them.
    expect(requests.map(({ route }) => route)).toEqual(['GET /prints/filament']);
    const between = requests[0]?.query.getAll('between') ?? [];
    expect(said(between.map((one) => new Date(one)))).toEqual(said(momentsOf('months', NOW, NOW)));
    expect(requests[0]?.query.has('spool')).toBe(false);
    // Twelve months are all that there is: no choice.
    expect(page.find('main select, header select').exists()).toBe(false);
  });

  it('is honest about a price that lacks some prints', async () => {
    const paid = { currency: 'EUR', grams: 500, price: 10, lost: 0 };
    await start({ 'GET /prints/filament': useOf([[at(2026, 12), 900]], { first: at(2026, 12), paid }) });
    expect(figures()).toEqual([
      'Filament used | 900 g | 1 filament, 1 material',
      'It cost | €10.00 | €20.00 a kilogram, for 500 g of it',
      'Lost | 0 g | every print was good',
      'On average | 900 g | a month',
    ]);
  });

  it('draws the months, with their numbers for everyone', async () => {
    await start({ 'GET /prints/filament': useOf(YEAR) });
    expect(page.findAll('.axis span').map((one) => one.text())).toEqual(['0 g', '100 g', '200 g', '300 g']);
    const columns = page.findAll('ol li');
    expect(columns.map((one) => one.get('.name').text()).join(' ')).toBe('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec');
    expect(columns[9]?.get('button').text()).toBe('October 2026: 190 g, 40 g of it lost');
    expect(columns[9]?.get('.tip').text()).toBe('October 2026190 g40 g of it lost');
    expect(columns[9]?.get('.lost').attributes('style')).toContain('height: 13.33');
    expect(columns[6]?.find('.good, .lost').exists()).toBe(false);
    // Only the highest one says its weight on the drawing.
    expect(page.findAll('.value').map((one) => one.text())).toEqual(['210 g']);
  });

  it('keeps round numbers on its scale, whatever the weights', async () => {
    const scales: string[] = [];
    for (const grams of [0.6, 7, 90, 610, 1400, 9300, 26000]) {
      const { wrapper } = await start({ 'GET /prints/filament': useOf([[at(2026, 12), grams, grams]]) });
      scales.push(page.findAll('.axis span').map((one) => one.text()).join(' '));
      expect(page.find('ol .good').exists()).toBe(false);
      wrapper.unmount();
    }
    expect(scales).toEqual([
      '0 g 1 g',
      '0 g 2 g 4 g 6 g 8 g', '0 g 50 g 100 g', '0 g 200 g 400 g 600 g 800 g', '0 g 500 g 1 kg 1.5 kg',
      '0 g 5 kg 10 kg', '0 g 10 kg 20 kg 30 kg',
    ]);
  });

  it('ranks filaments and materials, the most used first', async () => {
    const filaments = Array.from({ length: 13 }, (_, index) => ({
      name: index === 1 ? null : `Halden ${index}`, material: index === 2 ? null : 'PLA', color: null, look: null, grams: 1000 - 50 * index, lost: index ? 0 : 230,
    }));
    filaments.push({ name: null, material: null, color: null, look: null, grams: 5, lost: 0 });
    const materials = [{ material: 'PLA', grams: 900, lost: 0 }, { material: null, grams: 90, lost: 0 }];
    await start({ 'GET /prints/filament': useOf(YEAR, { filaments, materials }) });
    const rows = () => page.findAll('.filaments li').map((one) => one.text());
    expect(rows()).toHaveLength(10);
    expect(rows().slice(0, 3)).toEqual(['Halden 0PLA1 kg230 g lost', 'PLANo spool950 g', 'Halden 2900 g']);
    expect(page.findAll('.filaments .own')[1]?.attributes('style')).toContain('width: 95%');
    await page.findAll('button').find((one) => one.text() === 'Show all 14 filaments')?.trigger('click');
    expect(rows()).toHaveLength(14);
    expect(rows().at(-1)).toBe('Unknown filamentNo spool5 g');
    expect(page.findAll('.materials li').map((one) => one.text())).toEqual(['PLA900 g', 'Unknown filament90 g']);
    // What nobody knows is not one more filament.
    expect(figures()[0]).toBe('Filament used | 1.7 kg | 13 filaments, 1 material');
  });

  it('looks at another year, or at all of them', async () => {
    const first = at(2024, 11);
    const answers = [useOf(YEAR, { first }), useOf([[at(2024, 1), 0], [at(2025, 1), 400], [at(2026, 1), 900]], { first }), useOf([[at(2025, 1), 0]], { first, prints: 0 })];
    const { requests } = await start({ 'GET /prints/filament': () => answers.shift() });
    const list = page.get('header select');
    expect(list.findAll('option').map((one) => one.text())).toEqual(['Last 12 months', '2025', '2024', 'Since the beginning']);
    await list.setValue('all');
    await flushPromises();
    expect(said((requests[1]?.query.getAll('between') ?? []).map((one) => new Date(one)))).toEqual(['2024-1-1', '2025-1-1', '2026-1-1', '2027-1-1']);
    expect(page.text()).toContain('Year by year');
    expect(page.findAll('ol .name').map((one) => one.text())).toEqual(['2024', '2025', '2026']);
    expect(page.get('.about').text()).toBe('November 2024 to December 2026, 12 prints');
    // 26 months since the first print.
    expect(figures().at(-1)).toBe('On average | 50 g | a month');
    await list.setValue('2025');
    await flushPromises();
    expect(page.text()).toContain('No print in this period');
    expect(page.find('.about').exists()).toBe(false);
  });

  it('keeps the answer of the last question', async () => {
    const first = at(2024, 11);
    let late: (answer: FilamentUse) => void = () => {};
    const answers: unknown[] = [useOf(YEAR, { first }), new Promise((resolve) => (late = resolve)), useOf([[at(2024, 1), 7]], { first, prints: 1 })];
    await start({ 'GET /prints/filament': () => answers.shift() });
    const list = page.get('header select');
    await list.setValue('all');
    await flushPromises();
    // Until the answer comes, what is on screen is what was asked before.
    expect(page.text()).toContain('Month by month');
    await list.setValue('2024');
    await flushPromises();
    late(useOf([[at(2025, 1), 999]], { first, prints: 99 }));
    await flushPromises();
    expect(page.get('.about').text()).toContain('1 print');
  });

  it('says what to do when there is nothing, and tries again', async () => {
    const { requests } = await start({ 'GET /prints/filament': fail(503, 'network') }, '/filament/statistics', 'unused');
    expect(page.find('.statistics').exists()).toBe(false);
    serve({ 'GET /prints/filament': useOf([], { first: null, prints: 0 }) });
    await page.findAll('button').find((one) => one.text() === 'Try again')?.trigger('click');
    await flushPromises();
    expect(page.text()).toContain('Nothing to count yet');
    expect(requests).toHaveLength(1);
  });

  it('is beside the spools, at an address of its own', async () => {
    const { requests } = await start({ 'GET /prints/filament': useOf(YEAR) }, '/filament');
    expect(requests.map(({ route }) => route)).toEqual(['GET /spools']);
    await page.get('input[value="statistics"]').setValue();
    await flushPromises();
    expect(router.currentRoute.value.path).toBe('/filament/statistics');
    expect(page.find('.statistics').exists()).toBe(true);
    // The page is the same one: the keyboard stays where it was, and nothing is read twice.
    await page.get('input[value="spools"]').setValue();
    await flushPromises();
    expect(router.currentRoute.value.path).toBe('/filament');
    expect(requests.map(({ route }) => route)).toEqual(['GET /spools', 'GET /prints/filament']);
    expect(page.findAll('nav a').find((one) => one.text() === 'Filament')?.classes()).toContain('router-link-active');
  });

  it('does without anything that knows the spools', async () => {
    spoolsKnown = false;
    const plain = { name: null, material: 'PLA', look: null, grams: 20, lost: 0 };
    const filaments = [{ ...plain, color: '#ffd200' }, { ...plain, color: '#1f4fd0' }, { ...plain, color: null }, { ...plain, material: null, color: null }];
    const used = useOf(YEAR, { filaments });
    const { requests } = await start({ 'GET /prints/filament': used }, '/filament');
    // Nothing else to look at: no choice, and no word of a spool that nobody could choose.
    expect(page.find('input[value="spools"]').exists()).toBe(false);
    expect(page.findAll('nav a').map((one) => one.text())).toContain('Filament');
    const names = () => page.findAll('.filaments .title').map((one) => one.findAll('strong, .muted').map((word) => word.text()).join(' | '));
    expect(names()).toEqual(['PLA | Yellow', 'PLA | Blue', 'PLA', 'Unknown filament']);
    expect(requests.map(({ route }) => route)).toEqual(['GET /prints/filament']);
    page.element.replaceChildren();
    spoolsKnown = true;
    await start({ 'GET /prints/filament': used });
    expect(names()).toEqual(['PLA | Yellow, no spool', 'PLA | Blue, no spool', 'PLA | No spool', 'Unknown filament | No spool']);
  });

  it('does not exist without the journal', async () => {
    const { requests } = await start({}, '/filament/statistics', 'off');
    expect(page.find('input[value="statistics"]').exists()).toBe(false);
    expect(requests.map(({ route }) => route)).toEqual(['GET /spools']);
  });
});

describe('the use of a spool', () => {
  const RUST: Spool = {
    id: '8-1', number: '8', name: 'Halden Rust', brand: 'Halden', material: 'PLA', color: '#cf5a2b', look: null, left: 270, full: 1000,
    price_per_kg: null, location: null, used_at: null, page: null, source: 'Spoolman', zero_price: false,
  };
  const opened = async (use: FilamentUse, more: Partial<Spool> = {}) => {
    const requests = serve({ 'GET /prints/filament': use });
    const wrapper = await open(defineComponent(() => () => h(SpoolUse, { spool: { ...RUST, ...more } })));
    return { wrapper, requests, text: wrapper.findAll('dl > div').map((one) => one.text()).concat(wrapper.findAll('p').map((one) => one.text())) };
  };

  it('says how long the rest lasts', async () => {
    const { requests, text, wrapper } = await opened(useOf(YEAR, { first: at(2025, 6) }));
    expect(text).toEqual(['Used1.7 kg', 'Lost40 g', 'Lasts for2 months', 'At 142 g a month, as over the last year.']);
    expect(wrapper.find('.danger').exists()).toBe(true);
    expect(requests[0]?.query.get('spool')).toBe('8-1');
  });

  it('counts from the month it was started', async () => {
    const steps: [string, number][] = [[at(2026, 1), 0], [at(2026, 11), 20], [at(2026, 12), 10]];
    expect((await opened(useOf(steps, { first: at(2026, 11) }))).text).toEqual(['Used30 g', 'Lost0 g', 'Lasts for18 months', 'At 15 g a month, as since November.']);
    expect((await opened(useOf(steps, { first: at(2026, 11) }), { left: 1000 })).text[2]).toBe('Lasts forover 2 years');
    expect((await opened(useOf(steps, { first: at(2026, 11) }), { left: 3 })).text[2]).toBe('Lasts forunder a month');
  });

  it('says nothing that it cannot know', async () => {
    const started = useOf([[at(2026, 12), 300]], { first: at(2026, 12) });
    // A single month is not a habit.
    expect((await opened(started)).text).toEqual(['Used300 g', 'Lost0 g']);
    expect((await opened(useOf(YEAR), { left: null })).text).toHaveLength(2);
    expect((await opened(useOf([], { first: null, prints: 0 }))).wrapper.text()).toBe('');
  });
});
