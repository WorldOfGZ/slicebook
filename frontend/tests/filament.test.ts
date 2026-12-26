import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';

import type { Account, SessionState, Spool } from '@/api/client';
import AppNav from '@/components/AppNav.vue';
import { byColor, byPlace, byWeight, drawnColor, shareOf, shortNames, spareOf } from '@/spools';
import { useSession } from '@/stores/session';
import FilamentView from '@/views/filament/FilamentView.vue';

import { fail, open, serve } from './server';

const page = new DOMWrapper(document.body);
const spool = (id: string, name: string, more: Partial<Spool> = {}): Spool => ({
  id, number: id.split('-')[0] ?? id, name: `Snapmaker SnapSpeed ${name}`, brand: 'Snapmaker', material: 'PLA', color: '#8c9099', look: null, left: 900, full: 1000,
  price_per_kg: null, location: 'R1 E1', used_at: null, page: `http://nas:7912/spool/show/${id.split('-')[0]}`, source: 'Spoolman', zero_price: false, ...more,
});
const RED = spool('20-1764583200', 'Red', { color: '#e72f1d', left: 68, used_at: '2026-12-19T12:00:00Z' });
const SPOOLS = [
  RED,
  spool('4', 'Red', { color: '#e72f1d', left: 1000, location: 'Stock' }),
  spool('9', 'Blue', { color: '#003776', left: 738, location: 'R1 E10' }),
  spool('10', 'Black', { color: '#080a0d', left: 644, location: 'R1 E2' }),
  spool('2', 'Cool White', { color: '#d9dfe5', location: null }),
];
const ids = (spools: readonly Spool[]) => spools.map(({ number }) => number).join(' ');

describe('spools', () => {
  it('stand in their places, as people number them', () => {
    const found = byPlace(SPOOLS).map(({ place, spools }) => `${place}: ${ids(spools)}`);
    expect(found).toEqual(['R1 E1: 20', 'R1 E2: 10', 'R1 E10: 9', 'Stock: 4', 'null: 2']);
  });

  it('knows a place whatever the way it is written', () => {
    const typed = ['Étagère 1', 'etagere  1', 'Étagère 1 ', ' ', null].map((location, at) => spool(String(at), 'Red', { location }));
    expect(byPlace(typed).map(({ place, spools }) => `${place}: ${ids(spools)}`)).toEqual(['Étagère 1: 0 1 2', 'null: 3 4']);
  });

  it('follow the colour wheel, or what is left of them', () => {
    const more = [...SPOOLS, spool('30', 'Green', { color: '#2d9e59', left: null }), spool('31', 'Pink', { color: '#f24574' }), spool('32', 'Unknown', { color: null })];
    expect(ids(byColor(more))).toBe('4 20 30 9 31 2 10 32');
    expect(ids(byWeight(more))).toBe('20 10 9 2 31 32 4 30');
  });

  it('are named without what they all start with', () => {
    const { names, common } = shortNames(SPOOLS);
    expect(names.get('2')).toBe('Cool White');
    expect(names.get(RED.id)).toBe('Red');
    expect(common).toEqual(['Snapmaker SnapSpeed']);
    // Alone of its brand, there is nothing to compare it with.
    const others = [...SPOOLS, spool('40', '', { brand: 'Prusament', name: 'Prusament Galaxy Black' }), spool('41', '', { brand: null, name: '#41' })];
    expect(shortNames(others).names.get('40')).toBe('Galaxy Black');
    expect(shortNames(others).names.get('41')).toBe('#41');
    expect(shortNames(others).common).toEqual(['Snapmaker SnapSpeed', 'Prusament']);
    // Two spools of the same filament share everything: they keep their name.
    expect([...shortNames([RED, SPOOLS[1] as Spool]).names.values()]).toEqual(['SnapSpeed Red', 'SnapSpeed Red']);
  });

  it('are drawn as they are', () => {
    expect([drawnColor('#080a0d'), drawnColor('#003776'), drawnColor(null)]).toEqual(['#3b3b3b', '#003776', '#e4e7e8']);
    const share = (left: number | null, full: number | null) => shareOf({ ...RED, left, full });
    expect([share(345, 1000), share(250, 250), share(500, null), share(1100, 1000), share(null, 1000), share(-3, 1000)]).toEqual([0.345, 1, 0.5, 1, 1, 0]);
  });

  it('can be followed by another one of the same filament', () => {
    expect(spareOf(RED, SPOOLS)?.id).toBe('4');
    expect(spareOf(SPOOLS[1] as Spool, SPOOLS)).toBeUndefined();
  });
});

describe('the filament page', () => {
  const start = async (routes: Record<string, unknown>, on = true, account: Partial<Account> = {}, journal: SessionState['journal'] = 'used') => {
    const requests = serve(routes);
    const { defineComponent, h, onBeforeMount } = await import('vue');
    const Page = defineComponent({
      setup() {
        useSession().features = on ? ['filament_source'] : [];
        onBeforeMount(() => undefined);
        return () => [h(AppNav), h(FilamentView)];
      },
    });
    const wrapper = await open(Page, account, journal);
    return { wrapper, requests };
  };
  const names = () => page.findAll('main li strong, li strong').map((one) => one.text());

  it('shows the shelves, then every spool in another order', async () => {
    const { wrapper } = await start({ 'GET /spools': SPOOLS });
    expect(wrapper.text()).toContain('5 spools, 3.4 kg, PLA, Snapmaker SnapSpeed');
    expect(wrapper.findAll('h2').map((one) => one.text())).toEqual(['R1 E1', 'R1 E2', 'R1 E10', 'Stock', 'No place']);
    expect(names()).toEqual(['Red', 'Black', 'Blue', 'Red', 'Cool White']);
    expect(wrapper.findAll('li')[0]?.text()).toContain('68 g');
    expect(wrapper.findAll('li')[0]?.text()).toContain('Almost empty');
    const [first, second] = wrapper.findAll('.spool');
    expect(first?.get('img').attributes('src')).toContain('spool-1.webp');
    expect(second?.get('img').attributes('src')).toContain('spool-6.webp');
    await wrapper.get('select').setValue('left');
    expect(wrapper.findAll('h2')).toHaveLength(0);
    // Its place is then said next to its weight.
    expect(wrapper.findAll('li').map((one) => one.get('.muted').text())).toEqual([
      expect.stringContaining('R1 E1, 68 g'), 'R1 E2, 644 g', 'R1 E10, 738 g', '900 g', 'Stock, 1 kg',
    ]);
  });

  it('opens a card, with what the spool was used for', async () => {
    const print = { id: 'x', printed_at: '2026-12-19T12:00:00Z', result: 'success', cause: null, version: null, file_name: 'moon.3mf', number: 1, plate: null, printer: '', seconds: null, grams: 12, spools: [], cost: null, notes: '', failed_pieces: [], lost: null, lost_cost: null, author: null, photos: [] };
    const { requests } = await start({ 'GET /spools': SPOOLS, 'GET /prints': [{ project_id: 'p1', project: 'Game', print }], 'GET /prints/filament': fail(503, 'network'), 'GET /prints/settings': [] });
    await page.get('li button').trigger('click');
    await flushPromises();
    const card = page.get('[role="dialog"]');
    expect(card.get('h2').text()).toBe('Snapmaker SnapSpeed Red');
    expect(card.text()).toContain('of 1 kg');
    expect(card.text()).toContain('Another one of 1 kg can take over (Stock).');
    expect(card.findAll('dl > div').map((one) => one.text())).toEqual(['MaterialPLA', 'BrandSnapmaker', 'PlaceR1 E1', 'Last usedDec 19, 2026', 'Number20']);
    expect(card.text()).toContain('Game');
    const link = card.get('a[target="_blank"]');
    expect(link.text()).toBe('Open in Spoolman');
    expect(link.attributes()).toMatchObject({ href: 'http://nas:7912/spool/show/20', rel: 'noopener noreferrer' });
    // What it was used for could not be added up: the rest says enough.
    expect(card.text()).not.toContain('Use over 12 months');
    expect(requests.map(({ route }) => route)).toEqual(['GET /spools', 'GET /prints', 'GET /prints/settings', 'GET /prints/filament']);
    expect(card.text()).not.toContain('Settings that went well');
  });

  it('says what the filament of a spool printed well with', async () => {
    const worked = (nozzle: number, more = {}) => ({
      printer: 'Snapmaker U1', nozzle, bed: 60, surface: 'textured', prints: 4, profile: 'My PLA', printed_at: '2026-12-19T12:00:00Z', project_id: 'p1', project: 'Game', ...more,
    });
    let answer: unknown = [worked(220), worked(210, { bed: 0, prints: 1, profile: null, surface: null, printer: null }), worked(200, { bed: null }), worked(190)];
    const { wrapper, requests } = await start({ 'GET /spools': SPOOLS, 'GET /prints': [], 'GET /prints/filament': fail(503, 'network'), 'GET /prints/settings': () => answer });
    await wrapper.get('li button').trigger('click');
    await flushPromises();
    const asked = requests.find(({ route }) => route === 'GET /prints/settings');
    expect(Object.fromEntries(asked?.query ?? [])).toEqual({ name: 'Snapmaker SnapSpeed Red', material: 'PLA' });
    const card = page.get('[role="dialog"]');
    const lines = card.findAll('section li');
    expect(lines.map((one) => one.get('strong').text())).toEqual(['220 °C, bed 60 °C', '210 °C, bed not heated', '200 °C']);
    expect(lines[0]?.text()).toContain('4 good prints, Snapmaker U1, textured PEI, My PLA');
    expect(lines[0]?.text()).toContain('The last one: Game, Dec 19, 2026');
    expect(lines[0]?.get('a').attributes('href')).toBe('/projects/p1');
    expect(lines[1]?.get('.muted').text()).toBe('1 good print');

    // Nothing of a spool stays on the card of another one.
    answer = [];
    await wrapper.findAll('li button')[1]?.trigger('click');
    await flushPromises();
    expect(page.get('[role="dialog"]').text()).not.toContain('Settings that went well');
  });

  it('says in words what the drawing of a spool shows', async () => {
    const looks: Spool['look'][] = [
      { colors: ['#fcb8c6', '#fcda94', '#a5d4ca', '#fab293'], side_by_side: false, finishes: ['silk'] },
      { colors: ['#2b6ef1', '#9c37d3'], side_by_side: true, finishes: [] },
      { colors: [], side_by_side: false, finishes: ['matte', 'glow'] },
      null,
    ];
    const spools = looks.map((look, at) => spool(String(at + 1), `Kind ${at}`, { look }));
    const { wrapper } = await start({ 'GET /spools': spools, 'GET /prints': [], 'GET /prints/filament': fail(503, 'network'), 'GET /prints/settings': [] });
    const said: string[][] = [];
    for (const button of wrapper.findAll('li button')) {
      await button.trigger('click');
      await flushPromises();
      said.push(page.findAll('[role="dialog"] dl > div').map((one) => one.text()).filter((text) => /^(Colours|Finish)/.test(text)));
      if (said.length === 1) expect(page.get('[role="dialog"] .gauge > span').attributes('style')).toContain('linear-gradient');
    }
    expect(said).toEqual([['Colours4, one after the other', 'FinishSilk'], ['Colours2, side by side'], ['FinishMatte, Glows in the dark'], []]);
  });

  it('keeps the card next to the shelves on a wide screen', async () => {
    let turn = () => {};
    const room = { matches: true, addEventListener: (_: string, heard: () => void) => (turn = heard), removeEventListener: vi.fn() };
    vi.spyOn(window, 'matchMedia').mockReturnValue(room as unknown as MediaQueryList);
    const { wrapper } = await start({ 'GET /spools': [...SPOOLS].reverse(), 'GET /prints': [] });
    // Nothing is chosen, and what runs out is said.
    const card = wrapper.get('aside');
    const pressed = () => wrapper.findAll('li button[aria-pressed="true"]').map((one) => one.get('strong').text());
    expect(pressed()).toEqual([]);
    expect(card.get('h2').text()).toBe('Running out');
    expect(card.findAll('li').map((one) => one.text())).toEqual(['Red68 gAnother one of 1 kg can take over (Stock).']);
    await card.get('li button').trigger('click');
    await flushPromises();
    expect(card.get('h2').text()).toBe('Snapmaker SnapSpeed Red');
    expect(pressed()).toEqual(['Red']);
    expect(document.activeElement?.getAttribute('aria-pressed')).toBe('true');
    const black = () => wrapper.findAll('.shelves li button')[1];
    await black()?.trigger('click');
    expect(card.get('h2').text()).toBe('Snapmaker SnapSpeed Black');
    expect(pressed()).toEqual(['Black']);
    // Put away with a second click, or with its button.
    await black()?.trigger('click');
    expect(card.get('h2').text()).toBe('Running out');
    await black()?.trigger('click');
    await card.get('button[aria-label="Close"]').trigger('click');
    expect(pressed()).toEqual([]);
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    // The window is made smaller: no card opens by itself.
    room.matches = false;
    turn();
    await flushPromises();
    expect(wrapper.find('aside').exists()).toBe(false);
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    await wrapper.findAll('li button')[1]?.trigger('click');
    expect(page.find('[role="dialog"]').exists()).toBe(true);
    wrapper.unmount();
    expect(room.removeEventListener).toHaveBeenCalled();
  });

  it('says when nothing runs out, and when nothing can take over', async () => {
    const room = { matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() };
    vi.spyOn(window, 'matchMedia').mockReturnValue(room as unknown as MediaQueryList);
    const first = await start({ 'GET /spools': SPOOLS.slice(1) });
    expect(first.wrapper.get('aside').text()).toBe('No spool is running outChoose a spool to see its card.');
    first.wrapper.unmount();
    const { wrapper } = await start({ 'GET /spools': [RED] });
    expect(wrapper.get('aside li').text()).toContain('No other one is waiting.');
  });

  it('does without places when nobody wrote any', async () => {
    const loose = SPOOLS.map((one) => ({ ...one, location: null }));
    const { wrapper } = await start({ 'GET /spools': loose, 'GET /prints': [] });
    expect(wrapper.findAll('select option').map((one) => one.attributes('value'))).toEqual(['color', 'left']);
    expect(wrapper.findAll('h2')).toHaveLength(0);
    expect(wrapper.text()).not.toContain('No place');
    expect(names()).toEqual(['Red', 'Red', 'Blue', 'Cool White', 'Black']);
    await wrapper.get('li button').trigger('click');
    expect(page.get('[role="dialog"]').text()).not.toContain('Place');
  });

  it('warns of a spool that costs nothing, to those who follow costs', async () => {
    const free = spool('6', 'Burgundy', { zero_price: true });
    const first = await start({ 'GET /spools': [free], 'GET /prints': [] });
    await first.wrapper.get('li button').trigger('click');
    const card = page.get('[role="dialog"]');
    expect(card.text()).not.toContain('price');
    useSession().features = ['filament_source', 'cost_provider'];
    await flushPromises();
    expect(card.text()).toContain('Its price is zero in Spoolman. The one of its filament counts instead.');
  });

  it('says little of a spool of which little is known', async () => {
    const plain = spool('7', '', { name: 'PETG', brand: null, material: 'PETG', color: null, left: null, full: null, location: null, page: null });
    const { wrapper, requests } = await start({ 'GET /spools': [plain, RED] }, true, {}, 'off');
    expect(wrapper.text()).toContain('PETG, Unknown weight');
    await wrapper.findAll('li button')[1]?.trigger('click');
    await flushPromises();
    const card = page.get('[role="dialog"]');
    expect(card.findAll('dl > div').map((one) => one.text())).toEqual(['MaterialPETG', 'PlaceNo place', 'Last usedNever', 'Number7']);
    expect(card.find('.gauge').exists()).toBe(false);
    expect(card.find('a').exists()).toBe(false);
    expect(card.text()).toContain('moved and corrected');
    // The journal is off: nothing is asked of it.
    expect(requests.map(({ route }) => route)).toEqual(['GET /spools']);
  });

  it('is only in the menu when it can show something', async () => {
    const menu = () => page.findAll('nav a').map((one) => one.text());
    const { wrapper, requests } = await start({}, false, {}, 'off');
    expect(menu()).not.toContain('Filament');
    expect(wrapper.text()).toContain('The rest of Slicebook works without it.');
    expect(wrapper.get('a[href="/settings/integrations"]').text()).toBe('Integrations');
    expect(requests).toHaveLength(0);
    wrapper.unmount();
    // Prints that could be written down, and none that was.
    const nothing = { first: null, prints: 0, silent: 0, total: { grams: 0, lost: 0 }, paid: null, steps: [], filaments: [], materials: [] };
    const second = await start({ 'GET /prints/filament': nothing }, false, {}, 'unused');
    expect(menu()).not.toContain('Filament');
    expect(second.wrapper.text()).toContain('Nothing to count yet');
    second.wrapper.unmount();
    await start({ 'GET /spools': [] });
    expect(menu()).toContain('Filament');
    expect(page.text()).toContain('No spools');
  });

  it('shows no spool to those who only look', async () => {
    const { requests } = await start({ 'GET /prints/filament': fail(503, 'internal') }, true, { role: 'viewer' }, 'used');
    expect(page.findAll('nav a').map((one) => one.text())).toContain('Filament');
    expect(page.find('input[value="spools"]').exists()).toBe(false);
    expect(requests.map(({ route }) => route)).toEqual(['GET /prints/filament']);
  });

  it('tries again', async () => {
    const { wrapper } = await start({ 'GET /spools': fail(503, 'integration_failed') });
    expect(wrapper.find('[role="alert"], .notice').exists()).toBe(true);
    serve({ 'GET /spools': SPOOLS });
    await wrapper.findAll('button').find((one) => one.text() === 'Try again')?.trigger('click');
    await flushPromises();
    expect(names()).toHaveLength(5);
  });
});
