/** What people see when something goes wrong, on every page. */

import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { MeshoptSimplifier } from 'meshoptimizer/simplifier';
import { createPinia, setActivePinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';
import { defineComponent, h, onBeforeMount, type Component } from 'vue';

import type { Cost, Project, ProjectFile, Version } from '@/api/client';
import DropZone from '@/components/DropZone.vue';
import SearchBox from '@/components/SearchBox.vue';
import UiSecret from '@/components/UiSecret.vue';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import { canLighten } from '@/three/lighten';
import VersionDetails from '@/views/project/VersionDetails.vue';

import { EMPTY, fail, open } from './server';

const page = new DOMWrapper(document.body);
type Lazy = () => Promise<{ default: Component }>;

/** Each page with its address, as the application knows them. */
const PAGES = router
  .getRoutes()
  .filter(({ components }) => typeof components?.default === 'function')
  .map(({ path, components }) => ({ path, load: components?.default as unknown as Lazy }));

/** Fetching a page for the first time takes a while on a busy machine. */
const PATIENCE = 20_000;

beforeEach(() => setActivePinia(createPinia()));
afterEach(() => vi.useRealTimers());

describe('every page', () => {
  it('is there when its address is opened', async () => {
    expect(PAGES.length).toBeGreaterThan(18);
    for (const { path, load } of PAGES) expect((await load()).default, path).toBeTruthy();
  }, PATIENCE);

  /** These ask nothing when they open, or say in another way that they know nothing. */
  const SILENT = ['/sign-in', '/setup', '/join', '/new-password', '/settings', '/settings/about', '/search', '/dev/ui', '/:path(.*)*'];

  it.each(PAGES.filter(({ path }) => !SILENT.includes(path)))(
    'says that the server is in trouble: $path',
    async ({ path, load }) => {
      const { default: view } = await load();
      vi.spyOn(globalThis, 'fetch').mockImplementation(async () => fail(500, 'internal'));
      await router.push(path.replace(':id', 'p1')).catch(() => undefined);
      // As if everything was switched on.
      await open(
        defineComponent({
          setup() {
            onBeforeMount(() => (useSession().features = ['filament_source', 'printer_source']));
            return () => h(view);
          },
        }),
      );
      await flushPromises();
      expect(page.text()).toContain('Something went wrong');
    },
    PATIENCE,
  );
});

describe('looking for something', () => {
  it('goes on when an answer is lost', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => fail(500, 'internal'));
    await open(SearchBox);
    const input = page.get('input');
    await input.setValue('arm');
    await vi.advanceTimersByTimeAsync(1000);
    await flushPromises();
    expect(page.findAll('[role="option"]')).toHaveLength(0);
    // Nothing is looked for once the words are gone.
    const asked = vi.mocked(globalThis.fetch).mock.calls.length;
    await input.setValue('  ');
    await vi.advanceTimersByTimeAsync(1000);
    expect(globalThis.fetch).toHaveBeenCalledTimes(asked);
  });
});

describe('dropping files', () => {
  const drag = (type: string, files: File[] = [], types = ['Files']) => {
    const event = new Event(type, { cancelable: true });
    const dataTransfer = { types, files, dropEffect: '' };
    window.dispatchEvent(Object.assign(event, { dataTransfer }));
    return { event, dataTransfer };
  };
  const zone = (disabled = false) =>
    mount(DropZone, { props: { text: 'Drop here', disabled }, attachTo: document.body });

  it('says so while files are held, and forgets it when they leave', async () => {
    vi.useFakeTimers();
    zone();
    expect(drag('dragover').dataTransfer.dropEffect).toBe('copy');
    await flushPromises();
    expect(page.text()).toContain('Drop here');
    await vi.advanceTimersByTimeAsync(400);
    expect(page.text()).not.toContain('Drop here');
  });

  it('takes files, and neither folders nor a text', () => {
    const wrapper = zone();
    const arm = new File(['solid'], 'arm.stl');
    drag('drop', [arm, new File([], 'folder')]);
    drag('drop', [new File([], 'folder')]);
    // A selected text keeps doing what the browser does with it.
    expect(drag('dragover', [], ['text/plain']).event.defaultPrevented).toBe(false);
    expect(drag('drop', [], ['text/plain']).event.defaultPrevented).toBe(false);
    expect(wrapper.emitted('files')).toEqual([[[arm]]]);
  });

  it('leaves alone a picture of the page, which browsers take for a file', async () => {
    const wrapper = zone();
    const picture = document.body.appendChild(document.createElement('img'));
    const copy = new File(['webp'], 'picture.webp', { type: 'image/webp' });
    picture.dispatchEvent(new Event('dragstart', { bubbles: true }));
    expect(drag('dragover').dataTransfer.dropEffect).toBe('none');
    await flushPromises();
    expect(page.text()).not.toContain('Drop here');
    expect(drag('drop', [copy]).event.defaultPrevented).toBe(true);
    expect(wrapper.emitted('files')).toBeUndefined();
    // It was let go: what comes next is from elsewhere.
    picture.dispatchEvent(new Event('dragend', { bubbles: true }));
    drag('drop', [copy]);
    expect(wrapper.emitted('files')).toHaveLength(1);
    // One that the page removed meanwhile never says so.
    picture.dispatchEvent(new Event('dragstart', { bubbles: true }));
    picture.remove();
    drag('drop', [copy]);
    expect(wrapper.emitted('files')).toHaveLength(2);
  });

  it('refuses them without leaving the page', () => {
    const wrapper = zone(true);
    const { event, dataTransfer } = drag('dragover');
    expect([event.defaultPrevented, dataTransfer.dropEffect]).toEqual([true, 'none']);
    expect(drag('drop', [new File(['solid'], 'arm.stl')]).event.defaultPrevented).toBe(true);
    expect(wrapper.emitted('files')).toBeUndefined();
  });
});

describe('a text to copy', () => {
  it('only says that it was copied when it was', async () => {
    const wrapper = mount(UiSecret, { props: { label: 'Link', value: 'one' }, attachTo: document.body });
    const status = () => wrapper.get('[role="status"]').text();
    // Browsers have no clipboard over plain HTTP, and may refuse the older way too.
    document.execCommand = vi.fn(() => false);
    await wrapper.get('button').trigger('click');
    await flushPromises();
    expect(status()).toBe('');
    document.execCommand = vi.fn(() => true);
    await wrapper.get('button').trigger('click');
    await flushPromises();
    expect(status()).toBe('Copied');
    await wrapper.setProps({ value: 'two' });
    expect(status()).toBe('');
  });
});

describe('what a version costs', () => {
  const PARTS = { filament: 0.84, electricity: 0.06, machine: 0.23, preparation: 1.25, failures: 0.21 };
  const BASIS = {
    seconds: 8280, grams: 38, filament_price: 22, power: 110, electricity_price: 0.1985, machine_price: 0.1,
    minutes: 5, hourly_price: 15, failures: 8, margin: 40, tax: 20,
  };
  const show = async (cost: Partial<Cost>) => {
    const version = {
      number: 1, size: 1000, sent_as: null, created_at: '2026-12-21T18:00:00Z', details: null, shape: null, light: [], sources: [],
      cost: { total: 2.59, currency: 'EUR', parts: PARTS, basis: BASIS, sale: null, ...cost },
    } as unknown as Version;
    const file = { id: 'f1', name: 'arm.gcode', role: 'sliced', versions: [version] } as unknown as ProjectFile;
    // Only looked at: what is under the cost is told elsewhere.
    const project = { id: 'p1', role: 'viewer', files: [file], hardware: [], complete: EMPTY, members: [] } as unknown as Project;
    const wrapper = mount(VersionDetails, { props: { project, chosen: { file, version } }, attachTo: document.body });
    onTestFinished(() => wrapper.unmount());
    const button = wrapper.findAll('button').find((one) => one.text() === 'See the details');
    await button?.trigger('click');
    const dialog = new DOMWrapper(document.body).find('[role="dialog"]');
    /** What each line of the window says, by the name of its block. */
    const lines = () =>
      Object.fromEntries(
        dialog.findAll('section').map((block) => [
          block.attributes('aria-label'),
          block.findAll('dl > div').map((line) => line.findAll('dt, dd').map((one) => one.text().replace(/\u00a0/g, ' '))),
        ]),
      );
    return { text: wrapper.text(), button, dialog, lines };
  };

  it('is one figure, and the window has every amount with its numbers', async () => {
    const { text, dialog, lines } = await show({ sale: { price: 5.18, before_tax: 4.32, margin: 1.73, tax: 0.86 } });
    expect(text).toMatch(/Cost€2\.59\s*Selling price€5\.18/);
    expect(dialog.get('h2').text()).toBe('Costs and sale');
    expect(dialog.text()).toContain('arm.gcode, v1: 38 g, 2 h 18 min');
    expect(lines()).toEqual({
      Costs: [
        ['Filament', '€0.84', '38 g at €22.00 a kilogram'],
        // Its price keeps the decimals that a bill has.
        ['Electricity', '€0.06', '110 W for 2 h 18 min, at €0.1985 a kWh'],
        ['Wear of the printer', '€0.23', '2 h 18 min at €0.10 an hour'],
        ['Preparation', '€1.25', '5 min of your work at €15.00 an hour'],
        ['Failed prints', '€0.21', '8% of the prints'],
        ['Total cost', '€2.59'],
      ],
      Sale: [
        ['Margin', '€1.73', '40% of the price before tax'],
        ['Price before tax', '€4.32', '€2.59 ÷ (1 - 40%)'],
        ['Tax', '€0.86', '20% of the price before tax'],
        ['Selling price', '€5.18'],
      ],
    });
  });

  describe('filament by filament', () => {
    const used = (name: string | null, more: object = {}) => ({
      name, material: 'PLA', color: '#e72f1d', grams: 45, price_per_kg: 14.95, price: 0.67, price_of: 'spool', zero_price: false, ...more,
    }) as Cost['filaments'][number];

    it('has a line for each, with where its price comes from', async () => {
      const { dialog, lines } = await show({
        filaments: [
          used('SnapSpeed Red'),
          used('SnapSpeed Burgundy', { grams: 5, price: 0.07, zero_price: true }),
          used(null, { price_of: 'spools', grams: 3, price: 0.04 }),
          used(null, { material: 'PETG', color: null, grams: 9, price_per_kg: 22, price: 0.2, price_of: 'material' }),
          used(null, { material: null, grams: 2, price_per_kg: 15, price: 0.03, price_of: 'usual' }),
        ],
      });
      expect(lines().Costs?.[0]?.map((text: string) => text.replace(/\s+/g, ' '))).toEqual([
        'Filament',
        '€0.84',
        'Red, 45 g at €14.95 a kilogram€0.67',
        'Burgundy, 5 g at €14.95 a kilogram€0.07',
        'PLA, 3 g at €14.95 a kilogram, as your other spools€0.04',
        'PETG, 9 g at €22.00 a kilogram, your price€0.20',
        '2 g at €15.00 a kilogram, usual price€0.03',
        'Priced at zero in your filament manager: Burgundy. The price of the filament counts instead.',
      ]);
      // A colour that nobody told is not drawn.
      expect(dialog.findAll('.color')).toHaveLength(4);
      expect(dialog.get('.color').attributes('style')).toBe('background: rgb(231, 47, 29);');
    });

    it('does not say the same amount twice for a single one', async () => {
      const { lines } = await show({ filaments: [used('Red')] });
      expect(lines().Costs?.[0]).toEqual(['Filament', '€0.84', 'Red, 45 g at €14.95 a kilogram']);
    });
  });

  it('names the printer that has its own rate, and says what the rate is made of', async () => {
    const basis = { ...BASIS, machine_price: 0.2, machine_cost: 1000, machine_hours: 5000 };
    const { dialog, lines } = await show({ basis, printer: 'Snapmaker U1' });
    expect(dialog.text()).toContain('arm.gcode, v1: 38 g, 2 h 18 min, rate of Snapmaker U1');
    expect(lines().Costs).toContainEqual([
      'Wear of the printer', '€0.23', '2 h 18 min at €0.20 an hour (€1,000 over 5,000 h)',
    ]);
  });

  it('says no more than what counts in the price', async () => {
    const margin = await show({ sale: { price: 4.32, before_tax: 4.32, margin: 1.73, tax: 0 } });
    expect(margin.lines().Sale).toEqual([
      ['Margin', '€1.73', '40% of the selling price'],
      ['Selling price', '€4.32', '€2.59 ÷ (1 - 40%)'],
    ]);
  });

  it('says it of a tax alone as well', async () => {
    const tax = await show({ sale: { price: 3.11, before_tax: 2.59, margin: 0, tax: 0.52 } });
    expect(tax.lines().Sale).toEqual([
      ['Tax', '€0.52', '20% of the price before tax'],
      ['Selling price', '€3.11'],
    ]);
  });

  it('has no sale for those who do not sell, nor numbers that are not known', async () => {
    const { text, dialog, lines } = await show({ total: 1.2, parts: { filament: 0.9, glue: 0.3 }, basis: {} });
    expect(text).not.toContain('Selling price');
    expect(dialog.get('h2').text()).toBe('Costs');
    expect(lines()).toEqual({ Costs: [['Filament', '€0.90'], ['glue', '€0.30'], ['Total cost', '€1.20']] });
  });

  it('has nothing to open when nothing is known of it', async () => {
    const { text, button } = await show({ parts: {}, basis: {} });
    expect(text).toContain('€2.59');
    expect(button).toBeUndefined();
  });
});

describe('light copies', () => {
  it('are left out where compiled programs are refused', async () => {
    vi.spyOn(MeshoptSimplifier, 'ready', 'get').mockReturnValue(Promise.reject(new Error('refused')));
    expect(await canLighten()).toBe(false);
  });
});
