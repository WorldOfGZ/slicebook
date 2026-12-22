/** What people see when something goes wrong, on every page. */

import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { MeshoptSimplifier } from 'meshoptimizer/simplifier';
import { createPinia, setActivePinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { defineComponent, h, onBeforeMount, type Component } from 'vue';

import type { Project, ProjectFile, Version } from '@/api/client';
import DropZone from '@/components/DropZone.vue';
import SearchBox from '@/components/SearchBox.vue';
import UiSecret from '@/components/UiSecret.vue';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import { canLighten } from '@/three/lighten';
import VersionDetails from '@/views/project/VersionDetails.vue';

import { fail, open } from './server';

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
  const SILENT = ['/sign-in', '/setup', '/join', '/new-password', '/settings', '/search', '/dev/ui', '/:path(.*)*'];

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
  const show = (parts: Record<string, number>) => {
    const version = {
      number: 1, size: 1000, sent_as: null, created_at: '2026-12-21T18:00:00Z', details: null, shape: null, light: [], sources: [],
      cost: { total: 1.5, currency: 'EUR', parts },
    } as unknown as Version;
    const file = { id: 'f1', name: 'plate.gcode', role: 'sliced', versions: [version] } as unknown as ProjectFile;
    const project = { id: 'p1', files: [file], members: [] } as unknown as Project;
    return mount(VersionDetails, { props: { project, chosen: { file, version }, comparing: false } }).text();
  };

  it('is explained when there is more than one reason', () => {
    expect(show({ filament: 1.2, electricity: 0.3 })).toMatch(/filament \D*1\.20, electricity \D*0\.30/);
    expect(show({ filament: 1.5 })).not.toContain('Cost: ');
  });
});

describe('light copies', () => {
  it('are left out where compiled programs are refused', async () => {
    vi.spyOn(MeshoptSimplifier, 'ready', 'get').mockReturnValue(Promise.reject(new Error('refused')));
    expect(await canLighten()).toBe(false);
  });
});
