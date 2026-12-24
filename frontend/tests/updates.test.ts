import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { describe, expect, it } from 'vitest';

import type { Release, Updates, VersionState } from '@/api/client';
import AppNav from '@/components/AppNav.vue';
import ReleasesDialog from '@/components/ReleasesDialog.vue';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import { isNewer, unread } from '@/updates';
import HomeView from '@/views/HomeView.vue';
import ServerPage from '@/views/settings/ServerPage.vue';

import { fail, open, serve, signedIn } from './server';

const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');
async function click(text: string): Promise<void> {
  const button = page.findAll('button').find((one) => (one.attributes('aria-label') ?? one.text()) === text);
  if (!button) throw new Error(`no button "${text}"`);
  await button.trigger('click');
  // The window, and the code that reads its texts, are loaded when they are needed.
  await flushPromises();
  await new Promise((done) => setTimeout(done, 50));
  await flushPromises();
}

const release = (version: string, more: Partial<Release> = {}): Release => ({
  version, date: '2027-02-20', features: [], fixes: [], breaking: [], ...more,
});
const NOTES = [release('1.0.0', { date: null, features: ['Everything'], breaking: ['Start again'] }), release('0.9.0', { fixes: ['A leak'] })];
const NOTHING: Updates = {
  enabled: null, checked_at: null, problem: null, installed: '1.0.0', available: null, page: null, releases: [], notes: NOTES,
};
const LATE: Updates = {
  ...NOTHING, enabled: true, checked_at: '2027-02-21T09:00:00Z', available: '1.2.0', page: 'https://github.com/x/releases/tag/v1.2.0',
  releases: [release('1.2.0', { features: ['**Timelapses**'], fixes: ['Export'] }), release('1.1.0', { breaking: ['Give `library` to 1000'], fixes: ['Tags'] })],
};

/** The top of every page, as an administrator sees it. */
async function top(version: VersionState | undefined, answer: Updates, routes = {}) {
  const pinia = createPinia();
  setActivePinia(pinia);
  useSession().apply({ ...signedIn(), version });
  const requests = serve({ 'GET /updates': answer, 'POST /updates/read': undefined, ...routes });
  const wrapper = mount(AppNav, { global: { plugins: [pinia, router] }, attachTo: document.body });
  await flushPromises();
  return { wrapper, requests };
}
const known = (installed: string, available: string | null = null, read: string | null = null): VersionState =>
  ({ installed, available, asked: true, read });
const told = (requests: { route: string; body: unknown }[]) => requests.filter(({ route }) => route === 'POST /updates/read').map(({ body }) => body);

describe('versions', () => {
  it('are compared by their numbers', () => {
    expect(isNewer('1.10.0', '1.9.3')).toBe(true);
    expect(isNewer('1.9.3', '1.10.0')).toBe(false);
    expect(isNewer('1.0.0', '1.0.0')).toBe(false);
    expect(isNewer('0.1.0', '0.0.0-dev')).toBe(true);
  });

  it('are told until they are read', () => {
    // Someone who has just arrived did not miss anything.
    expect(unread(known('1.0.0'))).toBeUndefined();
    expect(unread(known('1.0.0', '1.2.0'))).toEqual({ kind: 'available', version: '1.2.0' });
    expect(unread(known('1.0.0', '1.2.0', '1.2.0'))).toBeUndefined();
    // Read before the update: nothing to say again after it.
    expect(unread(known('1.2.0', null, '1.2.0'))).toBeUndefined();
    expect(unread(known('1.2.0', null, '1.0.0'))).toEqual({ kind: 'news', version: '1.2.0' });
    // GitHub is not asked any more: the one in use is older than the one that was read.
    expect(unread(known('1.0.0', null, '1.2.0'))).toBeUndefined();
  });
});

describe('the label at the top of the pages', () => {
  it('opens what changed, and goes away', async () => {
    const { wrapper, requests } = await top(known('1.0.0', '1.2.0'), LATE);
    expect(wrapper.get('nav a[href="/settings"]').text()).toContain('1.2.0 available');
    expect(requests).toHaveLength(0);
    await click('1.2.0 available');
    expect(dialog().get('h2').text()).toBe('Slicebook 1.2.0 is available');
    expect(wrapper.text()).not.toContain('1.2.0 available');
    expect(told(requests)).toEqual([{ version: '1.2.0' }]);
  });

  it('goes away here too once it was read somewhere else', async () => {
    let read: string | null = '1.0.0';
    const { wrapper, requests } = await top(known('1.0.0', '1.2.0', read), LATE, {
      'GET /session': () => ({ ...signedIn(), version: known('1.0.0', '1.2.0', read) }),
    });
    const comeBack = async () => {
      document.dispatchEvent(new Event('visibilitychange'));
      await flushPromises();
    };
    await comeBack();
    expect(wrapper.text()).toContain('1.2.0 available');
    read = '1.2.0';
    await comeBack();
    expect(wrapper.text()).not.toContain('1.2.0 available');
    // Nothing is left to look for.
    const sent = requests.length;
    await comeBack();
    expect(requests).toHaveLength(sent);
    wrapper.unmount();
  });

  it('stays when nobody could be told, and only until the next page', async () => {
    const { wrapper } = await top(known('1.0.0', '1.2.0'), LATE, { 'POST /updates/read': fail(503, 'unavailable'), 'GET /session': fail(503, 'unavailable') });
    document.dispatchEvent(new Event('visibilitychange'));
    await flushPromises();
    expect(wrapper.text()).toContain('1.2.0 available');
    await click('1.2.0 available');
    expect(wrapper.text()).not.toContain('1.2.0 available');
  });

  it('takes over what a browser remembered by itself', async () => {
    localStorage.setItem('slicebook.news', '1.2.0');
    const { wrapper, requests } = await top(known('1.0.0', '1.2.0'), LATE);
    expect(wrapper.text()).not.toContain('1.2.0 available');
    expect(told(requests)).toEqual([{ version: '1.2.0' }]);
    expect(localStorage.getItem('slicebook.news')).toBeNull();
    wrapper.unmount();
    // Another one, which knew less than the account.
    localStorage.setItem('slicebook.news', '1.0.0');
    const late = await top(known('1.2.0', null, '1.2.0'), NOTHING);
    expect(told(late.requests)).toEqual([]);
    expect(localStorage.getItem('slicebook.news')).toBeNull();
  });

  it('says nothing to those who are not told', async () => {
    const { wrapper, requests } = await top(undefined, NOTHING);
    expect(wrapper.text()).not.toContain('available');
    expect(told(requests)).toEqual([]);
    wrapper.unmount();
    // What comes after this version will be news.
    expect(told((await top(known('1.0.0'), NOTHING)).requests)).toEqual([{ version: '1.0.0' }]);
  });
});

describe('what changed', () => {
  const show = async (answer: unknown) => {
    const pinia = createPinia();
    setActivePinia(pinia);
    serve({ 'GET /updates': answer });
    const wrapper = mount(ReleasesDialog, { props: { open: true }, global: { plugins: [pinia] }, attachTo: document.body });
    await flushPromises();
    await new Promise((done) => setTimeout(done, 50));
    await flushPromises();
    return wrapper;
  };
  const band = () => dialog().findAll('ol li').map((one) => one.text());
  const changes = () => dialog().get('.changes').text().replaceAll('\n', '');

  it('starts with what has to be done before the update', async () => {
    await show(LATE);
    expect(dialog().text()).toContain('2 versions since yours, 1.0.0.');
    expect(dialog().get('.before').text()).toMatch(/^To do before you updateGive library to 1000\s*1\.1\.0$/);
    expect(band()).toEqual(['Version 1.0.0InstalledBreaking change', 'Version 1.1.0Feb 20, 2027Breaking change', 'Version 1.2.0Feb 20, 2027']);
    expect(dialog().get('[aria-current]').text()).toContain('Version 1.2.0');
    expect(dialog().get('.changes strong').text()).toBe('Timelapses');
    expect(dialog().get('textarea').element.value).toBe('docker compose pull && docker compose up -d');
    expect(dialog().get('a[target="_blank"]').attributes('href')).toBe(LATE.page);
    // Another one, whose breaking change is not said twice.
    await dialog().findAll('ol button')[1]?.trigger('click');
    await flushPromises();
    expect(changes()).toBe('FixedTags');
    await dialog().findAll('ol button')[0]?.trigger('click');
    await flushPromises();
    expect(changes()).toBe('Breaking changeStart againNewEverything');
  });

  it('shows the version in use without asking anyone', async () => {
    await show(NOTHING);
    expect(dialog().get('h2').text()).toBe("What's new in Slicebook 1.0.0");
    expect(band()).toEqual(['Version 0.9.0Feb 20, 2027', 'Version 1.0.0InstalledBreaking change']);
    expect(changes()).toContain('Everything');
    expect(dialog().find('textarea').exists()).toBe(false);
  });

  it('does with little', async () => {
    const first = await show({ ...LATE, releases: [], notes: [] });
    expect(dialog().text()).toContain('What changed could not be read.');
    expect(dialog().find('ol').exists()).toBe(false);
    first.unmount();
    const second = await show({ ...NOTHING, installed: '0.0.0-dev', notes: [release('0.0.0-dev', { date: null, features: ['Everything'] })] });
    expect(dialog().get('h2').text()).toBe("What's new in the version under development");
    expect(dialog().find('ol').exists()).toBe(false);
    second.unmount();
    await show(fail(503, 'unavailable'));
    expect(dialog().text()).toContain('database');
  });
});

describe('asking GitHub', () => {
  const SETTINGS = { trusted_proxies: [], audit_days: 90, trash_days: 30, print_journal: true, public_address: null, max_upload_mb: 500, check_updates: null };
  const session = (asked: boolean) => ({ ...signedIn(), journal: 'off', version: { installed: '1.0.0', available: null, asked, read: '1.0.0' } });

  it('is a question, once', async () => {
    let asked = false;
    const requests = serve({
      'GET /projects': [], 'GET /recent-files': [], 'GET /waiting': [], 'GET /session': () => session(asked),
      'PUT /updates': () => ((asked = true), LATE),
    });
    await open(HomeView);
    expect(page.text()).not.toContain('new versions?');
    useSession().apply(session(false) as never);
    await flushPromises();
    expect(page.text()).toContain('neither your version, nor what this instance holds');
    await click('No, thank you');
    expect(requests.find(({ route }) => route === 'PUT /updates')?.body).toEqual({ enabled: false });
    expect(page.text()).not.toContain('new versions?');
  });

  it('is a switch in the settings, which says how it went', async () => {
    let answer: Updates = NOTHING;
    const requests = serve({
      'GET /settings': { settings: SETTINGS, seen_address: '' }, 'GET /session': session(true),
      'GET /updates': () => answer, 'PUT /updates': () => answer, 'PUT /settings': SETTINGS,
    });
    const wrapper = await open(ServerPage);
    expect(wrapper.text()).toContain('Version1.0.0');
    const flip = async () => {
      await wrapper.get('[role="switch"]').trigger('click');
      await flushPromises();
    };
    answer = { ...NOTHING, enabled: true, checked_at: LATE.checked_at, problem: 'not_ready' };
    await flip();
    expect(requests.find(({ route }) => route === 'PUT /updates')?.body).toEqual({ enabled: true });
    expect(wrapper.text()).toContain('GitHub names no version.');
    answer = { ...answer, problem: 'refused' };
    await flip();
    expect(wrapper.text()).toContain('GitHub refuses for now');
    answer = LATE;
    await flip();
    expect(wrapper.text()).toContain('Last checked: Feb 21, 2027');
    expect(wrapper.text()).toContain('Slicebook 1.2.0 is available');
    await click("What's new: Version");
    expect(dialog().get('h2').text()).toBe('Slicebook 1.2.0 is available');
  });
});
