import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Project, ProjectFile, Version } from '@/api/client';
import { canOpen, fitting, hasSlicers, SENDERS, SLICERS } from '@/slicers';
import { usePreferences } from '@/stores/preferences';
import type { Chosen } from '@/views/project/files';
import SlicerButton from '@/views/project/SlicerButton.vue';
import AccountPage from '@/views/settings/AccountPage.vue';

import { fail, open, serve } from './server';

const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');
const names = () => page.findAll('button').map((one) => one.attributes('aria-label') ?? one.text());

async function click(text: string, selector = 'button'): Promise<void> {
  const button = page.findAll(selector).find((one) => (one.attributes('aria-label') ?? one.text()).startsWith(text));
  if (!button) throw new Error(`no button "${text}"`);
  await button.trigger('click');
  await flushPromises();
}

const chosen = (name: string, slicer: string | null = null): Chosen => ({
  file: { id: 'f1', name } as ProjectFile,
  version: { number: 3, size: 49_300_000, details: slicer && { slicer, plates: [] } } as unknown as Version,
});
const ROUTE = 'POST /projects/p1/files/f1/versions/3/handover';
const PATH = '/s/open/secret/v003_game.3mf';

describe('slicers', () => {
  it('are for computers', () => {
    const on = (userAgent: string, maxTouchPoints = 0) => hasSlicers({ userAgent, maxTouchPoints });
    expect(on('Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/150', 10)).toBe(true);
    expect(on('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605')).toBe(true);
    // An iPad, then phones.
    expect(on('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605', 5)).toBe(false);
    expect(on('Mozilla/5.0 (iPhone; CPU iPhone OS 26_0) CriOS/150', 5)).toBe(false);
    expect(on('Mozilla/5.0 (Linux; Android 16) Chrome/150', 5)).toBe(false);
  });

  it('are proposed for what they open, the one that wrote the file first', () => {
    const own = ['cura', 'bambu-studio', 'snapmaker-orca', 'gone-since'];
    const found = (name: string, slicer?: string) => fitting(chosen(name, slicer), own).map(({ id }) => id);
    expect(found('game.3mf')).toEqual(['cura', 'bambu-studio', 'snapmaker-orca']);
    expect(found('game.3mf', 'Snapmaker_Orca-2.4.2')).toEqual(['snapmaker-orca', 'cura', 'bambu-studio']);
    expect(found('game.3mf', 'BambuStudio-02.03')).toEqual(['bambu-studio', 'cura', 'snapmaker-orca']);
    expect(found('arm.stl')).toEqual(['cura', 'snapmaker-orca']);
    expect(found('plate.gcode.3mf')).toEqual(['bambu-studio', 'snapmaker-orca']);
    expect([canOpen('arm.step'), canOpen('plate.gcode'), canOpen('notes.pdf')]).toEqual([true, false, false]);
  });

  it('get an address in the form that each one reads', () => {
    const link = (id: string) => SLICERS.find((one) => one.id === id)?.link(`http://nas:8020${PATH}`);
    const written = 'http%3A%2F%2Fnas%3A8020%2Fs%2Fopen%2Fsecret%2Fv003_game.3mf';
    expect(link('snapmaker-orca')).toBe(`snapmaker-orca://open?file=${written}`);
    expect(link('bambu-studio')).toBe(`bambustudio://open?file=${written}`);
    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Macintosh');
    expect(link('bambu-studio')).toBe(`bambustudioopen://${written}`);
  });
});

describe('the button that opens a file', () => {
  /** The links that the page opens, in place of a program that does not exist here. */
  const opened: string[] = [];
  const catchLink = (event: Event) => {
    const link = (event.target as Element).closest('a');
    if (!link) return;
    event.preventDefault();
    opened.push(link.href);
  };
  beforeEach(() => {
    opened.length = 0;
    document.addEventListener('click', catchLink);
  });
  afterEach(() => document.removeEventListener('click', catchLink));

  const start = async (file: Chosen, routes: Record<string, unknown> = { [ROUTE]: { path: PATH, until: '' } }) => {
    const requests = serve(routes);
    const { defineComponent, h } = await import('vue');
    const project = { id: 'p1' } as Project;
    const wrapper = await open(defineComponent({ setup: () => () => h(SlicerButton, { project, chosen: file }) }));
    return { wrapper, requests };
  };

  it('asks once which slicers are there, then opens at once', async () => {
    const { wrapper, requests } = await start(chosen('game.3mf', 'Snapmaker_Orca-2.4.2'));
    await click('Open in a slicer');
    expect(dialog().text()).toContain('a browser cannot tell');
    expect(dialog().text()).toContain('PrusaSlicer only accepts two sites');
    // The one that wrote the file is already ticked.
    expect(dialog().findAll('[role="switch"][aria-checked="true"]').map((one) => one.attributes('aria-label'))).toEqual(['Snapmaker Orca']);
    await dialog().get('[aria-label="Bambu Studio"]').trigger('click');
    expect(requests).toHaveLength(0);
    await click('Open in Snapmaker Orca', '[role="dialog"] button');
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(opened).toEqual([`snapmaker-orca://open?file=${encodeURIComponent(window.location.origin + PATH)}`]);
    expect(wrapper.get('[role="status"]').text()).toContain('Sent to Snapmaker Orca. Nothing opens?');
    expect(wrapper.text()).not.toContain('it is your Slicebook');
    expect(localStorage.getItem('slicebook.slicers')).toBe('snapmaker-orca bambu-studio');
    await click('Open in Snapmaker Orca');
    expect(opened).toHaveLength(2);
  });

  it('has the other ways in its menu', async () => {
    localStorage.setItem('slicebook.slicers', 'orcaslicer bambu-studio');
    const { wrapper } = await start(chosen('game.3mf'));
    const menu = page.findAll('button').find((one) => one.attributes('aria-label') === 'Other ways to open game.3mf');
    await menu?.trigger('keydown', { key: 'Enter' });
    await flushPromises();
    const lines = page.findAll('[role="menuitem"]').map((one) => one.text());
    expect(lines).toEqual(['Open in Bambu Studio', 'Download49.3 MB', 'Choose my slicers']);
    await click('Open in Bambu Studio', '[role="menuitem"]');
    expect(opened[0]).toMatch(/^bambustudio:/);
    expect(wrapper.text()).toContain('If it asks whether the site can be trusted, it is your Slicebook.');
    // The last used comes first.
    expect(names()).toContain('Open in Bambu Studio');
    expect(usePreferences().slicers).toEqual(['bambu-studio', 'orcaslicer']);
  });

  it('says why nothing was sent', async () => {
    localStorage.setItem('slicebook.slicers', 'orcaslicer');
    const { wrapper } = await start(chosen('game.3mf'), { [ROUTE]: fail(404, 'file_missing') });
    await click('Open in OrcaSlicer');
    expect(opened).toEqual([]);
    expect(wrapper.get('[role="alert"]').text()).not.toBe('');
    expect(wrapper.get('[role="status"]').text()).toBe('');
  });

  it('downloads what the server can give, and says why it cannot', async () => {
    localStorage.setItem('slicebook.slicers', 'orcaslicer');
    const content = '/projects/p1/files/f1/versions/3/content';
    let there = false;
    const { wrapper } = await start(chosen('game.3mf'), {
      [`GET ${content}`]: () => (there ? new Response('P', { status: 206 }) : fail(503, 'library_unavailable')),
    });
    const download = async () => {
      const menu = page.findAll('button').find((one) => one.attributes('aria-label') === 'Other ways to open game.3mf');
      await menu?.trigger('keydown', { key: 'Enter' });
      await flushPromises();
      await click('Download', '[role="menuitem"]');
    };
    await download();
    expect(opened).toEqual([]);
    expect(wrapper.get('[role="alert"]').text()).toContain('The server cannot reach the library.');
    there = true;
    await download();
    expect(opened).toEqual([`${window.location.origin}/api/v1${content}`]);
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  });

  it('is set up from the account too', async () => {
    serve({});
    const wrapper = await open(AccountPage);
    expect(wrapper.text()).toContain('None chosen');
    await click('Change: My slicers');
    await dialog().get('[aria-label="Cura"]').trigger('click');
    expect(wrapper.text()).toContain('Cura');
    expect(usePreferences().slicers).toEqual(['cura']);
    await dialog().get('[aria-label="Cura"]').trigger('click');
    expect(localStorage.getItem('slicebook.slicers')).toBeNull();
  });
});

describe('the window that lets a slicer send its files here', () => {
  const texts = () => dialog().findAll('textarea').map((one) => one.element.value);
  const start = async (routes: Record<string, unknown> = {}) => {
    const requests = serve(routes);
    await open(AccountPage);
    await click('Change: My slicers');
    await click('Set up sending');
    return requests;
  };

  it('opens on a slicer of this computer, and says what each one calls things', async () => {
    localStorage.setItem('slicebook.slicers', 'cura bambu-studio');
    const requests = await start();
    // It took the place of the other window.
    expect(page.findAll('[role="dialog"]')).toHaveLength(1);
    expect(dialog().get('h2').text()).toBe('Send from a slicer');
    const list = dialog().get('select');
    expect(list.findAll('option').map((one) => one.text())).toEqual(SENDERS.map(({ name }) => name));
    expect(list.element.value).toBe('bambu-studio');
    const said = async (id: string) => {
      await list.setValue(id);
      return dialog().text();
    };
    const bambu = await said('bambu-studio');
    expect(bambu).toContain('Only with a printer that is not a Bambu Lab');
    expect(bambu).toContain('choose OctoPrint.');
    expect(bambu).toContain('Not on Print: Slicebook never starts a print.');
    const orca = await said('orcaslicer');
    expect(orca).toContain('first tick "Use 3rd-party print host"');
    expect(orca).toContain('choose Octo/Klipper.');
    expect(orca).toContain('yours would lose the address that it has now');
    expect(await said('snapmaker-orca')).toContain('Not with a Snapmaker U1');
    const prusa = await said('prusaslicer');
    expect(prusa).toContain('choose Add physical printer.');
    expect(prusa).toContain('click on Send to printer, then on Upload');
    expect(prusa).not.toContain('icon of a signal');
    expect(dialog().find('.notice').exists()).toBe(false);
    // Looking makes nothing.
    expect(requests).toEqual([]);
    expect(texts()).toEqual([`${window.location.origin}/s/send`]);
  });

  it('makes one key for each slicer, which only sends files', async () => {
    let count = 0;
    const requests = await start({ 'POST /me/tokens': () => ({ token: { id: 't1' }, secret: `sb_${(count += 1)}` }) });
    expect(dialog().get('select').element.value).toBe('orcaslicer');
    await click('Make the key');
    expect(requests.map(({ body }) => body)).toEqual([{ name: 'OrcaSlicer', scope: 'send', days: null, project_id: null }]);
    expect(texts()[1]).toBe('sb_1');
    expect(dialog().text()).toContain('Shown only now.');
    await dialog().get('select').setValue('prusaslicer');
    expect(texts()).toHaveLength(1);
    await click('Make the key');
    expect(requests[1]?.body).toMatchObject({ name: 'PrusaSlicer' });
    // The first one is still there to be copied.
    await dialog().get('select').setValue('orcaslicer');
    expect(texts()[1]).toBe('sb_1');

    // Closed, it forgets them, and the list of slicers comes first again.
    await click('Close', '[role="dialog"] button');
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    await click('Change: My slicers');
    expect(dialog().get('h2').text()).toBe('My slicers');
    await click('Set up sending');
    expect(texts()).toHaveLength(1);
  });

  it('says why there is no key', async () => {
    await start({ 'POST /me/tokens': fail(503, 'library_unavailable') });
    await click('Make the key');
    expect(dialog().get('[role="alert"]').text()).not.toBe('');
    expect(texts()).toHaveLength(1);
  });
});
