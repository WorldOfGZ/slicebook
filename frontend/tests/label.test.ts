import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { encode } from 'uqr';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Print, Project, Version } from '@/api/client';
import LabelCard from '@/components/LabelCard.vue';
import { addressOf, isLocal, leadsTo, placeOf } from '@/label';
import { router } from '@/router';
import { usePreferences } from '@/stores/preferences';
import { useSession } from '@/stores/session';
import ProjectView from '@/views/project/ProjectView.vue';

import { EMPTY, NOBODY, open, serve, signedIn, TAKEN } from './server';

vi.mock('@/three/read', () => ({ formatOf: () => undefined }));

const PROJECT = '01a2afa6-5365-7179-9450-e1b4cbd17e8b';
const FILE = 'ffffffff-fbff-7fff-bfff-ffffffffffff';
const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');

describe('the address of a label', () => {
  it('is short, and leads to the window that prints again', () => {
    const address = addressOf('https://prints.example.com', PROJECT, FILE, placeOf(3, 2));
    // In 37 dots: large enough for a label of 3 cm and an old phone.
    expect(encode(address, { ecc: 'M', border: 0 }).size).toBeLessThanOrEqual(41);
    const [, project = '', file = '', place = ''] = new URL(address).pathname.split('/').slice(1);
    expect([project, file].map((one) => one.length)).toEqual([22, 22]);
    expect(leadsTo({ project, file, place })).toEqual({ path: `/projects/${PROJECT}`, query: { file: FILE, print: '3.2' } });
    expect(placeOf(3)).toBe('3');
    expect(placeOf(3, null)).toBe('3');
  });

  it.each(['', 'short', '!!!', 'A'.repeat(23)])('leads nowhere when it is damaged: "%s"', (project) => {
    expect(leadsTo({ project, file: 'A'.repeat(22), place: '1' })).toEqual({ path: '/unknown' });
  });

  it('is followed by the application, once signed in', async () => {
    setActivePinia(createPinia());
    serve({ 'GET /session': { state: 'signed_out' } });
    const { pathname } = new URL(addressOf('http://nas', PROJECT, FILE, '2'));
    await router.push(pathname);
    expect(router.currentRoute.value.path).toBe('/sign-in');
    expect(router.currentRoute.value.query.next).toBe(`/projects/${PROJECT}?file=${FILE}&print=2`);
    useSession().apply(signedIn());
    await router.push('/p/nonsense/nonsense/1');
    expect(router.currentRoute.value.path).toBe('/unknown');
  });

  it.each([
    ['http://localhost:8020', true], ['http://127.0.0.1', true], ['http://[::1]:8020', true],
    ['http://192.168.1.20:8020', false], ['https://localhost.example.com', false],
  ])('knows that %s only works here: %s', (address, local) => {
    expect(isLocal(address)).toBe(local);
  });
});

const version = (number: number, more: Partial<Version> = {}): Version => ({
  number, size: 1000, sha256: `hash-${number}`, sent_as: null, comment: '', created_at: `2026-12-1${number}T18:00:00Z`,
  author: 'owner', analysis: 'done', details: null, shape: null, picture: null, light: [], cost: null, side: 0, sources: [], ...more,
});
const plate = (number: number, grams: number) => ({
  number, name: '', seconds: 7200, grams, layers: 320, objects: [], picture: false, pieces: [], filaments: [{ type: 'PETG', color: '#f0b010', grams, metres: 20 }],
});
const details = (...plates: ReturnType<typeof plate>[]) => ({
  slicer: 'OrcaSlicer 2.5', printer: 'Workshop printer', nozzle: 0.4, layer_height: 0.2, plates, bed: [], personal: [], variants: [], photos: 0, slicing: null,
}) as unknown as Version['details'];
const print: Print = {
  id: 'a', printed_at: '2026-11-03T20:15:00Z', result: 'success', cause: null, version: { file_id: FILE, number: 1 }, file_name: 'arm.gcode', number: 1,
  plate: null, printer: 'Workshop printer', seconds: 3600, grams: 50, notes: '', author: 'owner', photos: [], cost: null, failed_pieces: [], lost: null, lost_cost: null,
  spools: [{ id: '1', source: 'Spoolman', name: 'Halden Yellow', material: 'PETG', color: '#f0b010', look: null, grams: 50 }],
};
const project = (own: Version, more: Partial<Project> = {}): Project => ({
  id: PROJECT, title: 'Camera mount', description: '', status: 'active', role: 'viewer', tags: [], cover: null, folder: 'camera-mount', ...NOBODY, size: TAKEN,
  created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z', notes: [], photos: [], links: [], hardware: [], complete: EMPTY, made: null, planned: [], prints: [],
  files: [{ id: FILE, name: 'arm.gcode', role: 'sliced', color: null, cleaned: true, good: null, quantity: 1, yields: 1, versions: [own] }],
  members: [{ user_id: 'owner-id', username: 'owner', role: 'owner' }], ...more,
});

/** The window, from the menu of the project. */
async function label(of: Project, publicAddress: string | null = 'https://prints.example.com') {
  serve({ [`GET /projects/${PROJECT}`]: of, 'GET /prints': [] });
  await router.push(`/projects/${PROJECT}`);
  const wrapper = await open(ProjectView, {}, 'used');
  useSession().publicAddress = publicAddress ?? undefined;
  await wrapper.get('.top button').trigger('click');
  await flushPromises();
  await vi.waitFor(() => expect(page.findAll('[role="menuitem"]').length).toBeGreaterThan(0));
  await page.findAll('[role="menuitem"]').find((one) => one.text() === 'Print a label')?.trigger('click');
  await flushPromises();
  await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true), { timeout: 4000 });
  return wrapper;
}
const words = () => dialog().findAll('.words > *').map((one) => one.text());
const press = async () => {
  await dialog().findAll('button').find((one) => one.text() === 'Print')?.trigger('click');
  await flushPromises();
};

describe('a label', () => {
  /** What the browser was asked to print: the paper, and the labels on it. */
  const printed: { paper: string; labels: number; start?: string }[] = [];
  beforeEach(async () => {
    setActivePinia(createPinia());
    await router.push('/unknown');
    printed.length = 0;
    vi.stubGlobal('CSSStyleSheet', class {
      text = '';
      replaceSync(text: string) { this.text = text; }
    });
    Object.defineProperty(document, 'adoptedStyleSheets', { value: [], writable: true, configurable: true });
    vi.stubGlobal('print', () => {
      const [sheet] = document.adoptedStyleSheets as unknown as { text: string }[];
      const all = document.querySelectorAll<HTMLElement>('.printed .place');
      printed.push({ paper: sheet?.text ?? '', labels: all.length, start: all[0]?.style.gridArea || [all[0]?.style.gridRowStart, all[0]?.style.gridColumnStart].join('/') });
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it('says what someone without a phone needs', async () => {
    await label(project(version(1, { details: details(plate(1, 60)) })));
    expect(words()).toEqual(['Camera mount', 'arm.gcode, v1', 'PETG 60 g', 'layer 0.2 mm, nozzle 0.4 mm']);
    expect(dialog().get('svg[role="img"]').attributes('aria-label')).toBe('QR code of arm.gcode, v1');
    expect(dialog().text()).toContain('The code leads to https://prints.example.com.');
  });

  it('names the filament that went well, and its plate', async () => {
    const two = version(1, { details: details(plate(1, 60), plate(2, 10)) });
    const wrapper = await label(project(two));
    expect(words().slice(1, 3)).toEqual(['arm.gcode, v1, Plate 1', 'PETG 60 g']);
    wrapper.unmount();
    await label(project(version(1, { details: details(plate(1, 60)) }), { prints: [print] }));
    expect(words()[2]).toBe('Halden Yellow 50 g');
  });

  it('names a spool that is gone since', async () => {
    const [spool] = print.spools;
    const gone = { ...print, spools: spool ? [{ ...spool, id: '' }] : [] };
    await label(project(version(1, { details: details(plate(1, 60)) }), { prints: [gone] }));
    expect(words()[2]).toBe('Halden Yellow 50 g');
  });

  it('keeps to its name when nothing is known of the file', async () => {
    await label(project(version(1)));
    expect(words()).toEqual(['Camera mount', 'arm.gcode, v1']);
  });

  it('warns when its address only works on this computer', async () => {
    await label(project(version(1)), null);
    expect(window.location.origin).toContain('localhost');
    expect(dialog().text()).toContain('This address only works on this computer.');
  });

  it('is printed alone, on a paper of its size', async () => {
    await label(project(version(1)));
    expect(document.querySelector('.printed')).toBeNull();
    await press();
    expect(printed).toEqual([expect.objectContaining({ paper: '@page { size: 50mm 30mm; margin: 0 }', labels: 1 })]);
    window.dispatchEvent(new Event('afterprint'));
    await flushPromises();
    expect(document.querySelector('.printed')).toBeNull();
    expect(document.adoptedStyleSheets).toHaveLength(0);
  });

  it('remembers its format, and fills what is left of a sheet', async () => {
    const wrapper = await label(project(version(1)));
    await dialog().get('select').setValue('wide');
    await press();
    expect(printed.at(-1)?.paper).toContain('62mm 29mm');
    await dialog().get('select').setValue('sheet');
    expect(localStorage.getItem('slicebook.label')).toBe('sheet');
    await press();
    // A phone never says that it is done: the paper of before is not there any more.
    expect(document.adoptedStyleSheets).toHaveLength(1);
    expect(printed.at(-1)).toMatchObject({ paper: '@page { size: A4; margin: 0 }', labels: 24 });
    const [count, first] = dialog().findAll('input[type="number"]');
    await first?.setValue('5');
    await press();
    expect(printed.at(-1)).toMatchObject({ labels: 20 });
    expect(printed.at(-1)?.start).toMatch(/^2\s*\/\s*2/);
    await count?.setValue('3');
    await press();
    expect(printed.at(-1)?.labels).toBe(3);
    for (const wrong of ['', '-4', 'x']) {
      await count?.setValue(wrong);
      await press();
      expect(printed.at(-1)?.labels).toBe(1);
    }
    wrapper.unmount();
    expect(document.adoptedStyleSheets).toHaveLength(0);
    setActivePinia(createPinia());
    expect(usePreferences().label).toBe('sheet');
  });

  it('has the size of its paper', () => {
    const of = (format: 'small' | 'sheet') =>
      mount(LabelCard, { props: { format, address: 'https://a.example', code: 'Code', title: 'Arm', lines: [] } }).get('.place').attributes('style');
    expect(of('small')).toContain('--width: 50; --height: 30');
    expect(of('sheet')).toContain('--width: 70; --height: 37');
  });
});
