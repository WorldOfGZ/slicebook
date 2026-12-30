import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createI18n } from 'vue-i18n';
import { createMemoryHistory, createRouter } from 'vue-router';

import shareEn from '../share/locales/en.json';
import type { PublicFile, PublicView } from '../share/link';
import type { ImportFolder, Project, SearchHit, Share } from '@/api/client';
import { isLocal } from '@/browser';
import SearchBox from '@/components/SearchBox.vue';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import ShareDialog from '@/views/project/ShareDialog.vue';
import SearchView from '@/views/SearchView.vue';
import ImportPage from '@/views/settings/ImportPage.vue';
import SharesPage from '@/views/settings/SharesPage.vue';

import { agree, fail, followed, open, serve } from './server';

// Drawing needs a graphics card: tests/objects.test.ts and the end-to-end tests cover it.
vi.mock('@/components/ObjectViewer.vue', async () => {
  const { defineComponent, h } = await import('vue');
  const viewer = defineComponent({
    props: { source: { type: Object, required: true }, large: Boolean },
    emits: ['update:large', 'failed'],
    setup: (props, { emit }) => () =>
      h('div', {
        class: 'viewer',
        'data-url': props.source.url,
        'data-light': props.source.light,
        'data-large': String(props.large),
        onClick: () => emit('failed'),
        onDblclick: () => emit('update:large', !props.large),
      }),
  });
  // The test tools look for these on whatever is loaded late.
  return { default: viewer, __esModule: true, __isTeleport: false, __isKeepAlive: false };
});

const page = new DOMWrapper(document.body);

async function click(text: string): Promise<void> {
  const button = page
    .findAll('button')
    .find((one) => (one.attributes('aria-label') ?? one.text()) === text);
  if (!button) throw new Error(`no button "${text}"`);
  await button.trigger('click');
  await flushPromises();
}

const file = (id: string, name: string, more: Partial<PublicFile> = {}): PublicFile => ({
  id, name, key: null, role: 'mesh', size: 1_200_000, color: null, side: 0, shape: null, picture: false, light: [], plates: [], ...more,
});
const VIEW: PublicView = {
  title: 'Camera mount',
  key: null,
  description: 'Print it flat',
  designer: '',
  license: '',
  origin: '',
  first: null,
  files: [
    file('f1', 'notes.pdf', { role: 'other' }),
    file('f2', 'arm.stl', { picture: true }),
    file('f3', 'arm.gcode', {
      role: 'sliced',
      plates: [{ number: 1, name: '', seconds: 9360, grams: 41.2, filaments: ['PETG'], picture: true }],
    }),
  ],
  notes: [{ title: 'Assembly', content: 'Glue it' }],
  photos: [{ id: 'ph1', key: null, caption: 'Front', width: 600, height: 800, framing: 20 }],
  links: [{ title: 'Screw', url: 'https://example.com/screw' }],
  contact: '',
};

describe('public page', () => {
  beforeEach(() => {
    window.history.replaceState({}, '', '/s/s3cret');
    // The key of a password is kept by the module: each test is a new visit.
    vi.resetModules();
  });

  async function visit(routes: Record<string, unknown>) {
    const requests = serve(routes);
    const { default: ShareApp } = await import('../share/ShareApp.vue');
    const missing = (_locale: string, key: string) => {
      throw new Error(`missing translation: ${key}`);
    };
    const i18n = createI18n({ legacy: false, locale: 'en', messages: { en: shareEn }, missing });
    const wrapper = mount(ShareApp, { global: { plugins: [i18n] }, attachTo: document.body });
    await flushPromises();
    await vi.dynamicImportSettled();
    return { wrapper, requests };
  }

  it('says nothing about why a link does not work', async () => {
    const { wrapper } = await visit({ 'GET /s/s3cret/data': fail(404, 'not_found') });
    expect(wrapper.get('h1').text()).toBe('This link leads nowhere');
    expect(document.title).toBe('This link leads nowhere - Slicebook');
  });

  it('shows a project, and asks for nothing outside of the link', async () => {
    const { wrapper, requests } = await visit({ 'GET /s/s3cret/data': VIEW });
    expect(document.title).toBe('Camera mount - Slicebook');
    for (const text of ['Print it flat', 'Glue it', 'Front', '2 h 36 min, 41 g, PETG, 1.2 MB']) {
      expect(wrapper.text()).toContain(text);
    }
    // The same part of a photo as in the project.
    expect(wrapper.get('img[alt="Front"]').attributes('style')).toContain('object-position: 20% 20%');
    // The first file that can be drawn, not the first file.
    expect(wrapper.get('.viewer').attributes('data-url')).toBe('/s/s3cret/files/f2?view=1');
    await wrapper.findAll('.files button')[2]?.trigger('click');
    expect(wrapper.find('.viewer').exists()).toBe(false);
    expect(wrapper.get('.object img').attributes('src')).toBe('/s/s3cret/picture/f3?plate=1');
    const own = wrapper.findAll('[href], [src]').map((one) => one.attributes('href') ?? one.attributes('src'));
    expect(own.filter((url) => !url?.startsWith('/s/s3cret/'))).toEqual(['https://example.com/screw']);
    expect(requests).toHaveLength(1);
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });

  it('names who designed the model', async () => {
    const signed = { ...VIEW, designer: 'Marie', license: 'CC BY-NC 4.0', origin: 'https://example.com/12' };
    const { wrapper } = await visit({ 'GET /s/s3cret/data': signed });
    const line = wrapper.get('.credit');
    expect(line.text()).toBe('Designed by Marie, CC BY-NC 4.0, original page');
    expect(line.findAll('a').map((one) => one.attributes('href'))).toEqual([
      'https://creativecommons.org/licenses/by-nc/4.0/', 'https://example.com/12',
    ]);
  });

  it('says who runs the site, when there is someone to name', async () => {
    const { wrapper } = await visit({ 'GET /s/s3cret/data': { ...VIEW, contact: 'Kim, kim@example.com' } });
    expect(wrapper.get('footer').text()).toBe('Who runs this site: Kim, kim@example.comShared with Slicebook');
    const { wrapper: other } = await visit({ 'GET /s/s3cret/data': VIEW });
    expect(other.get('footer').text()).toBe('Shared with Slicebook');
  });

  it('opens on the file that stands for the project', async () => {
    const { wrapper } = await visit({ 'GET /s/s3cret/data': { ...VIEW, first: 'f3' } });
    expect(wrapper.get('.object img').attributes('src')).toBe('/s/s3cret/picture/f3?plate=1');
  });

  it('shows the picture when the object cannot be drawn', async () => {
    const { wrapper } = await visit({ 'GET /s/s3cret/data': VIEW });
    await wrapper.get('.viewer').trigger('click');
    expect(wrapper.get('.object img').attributes('src')).toBe('/s/s3cret/picture/f2');
  });

  it('only draws a heavy object from its light copy', async () => {
    const heavy = (light: number[]) => ({ ...VIEW, files: [file('f2', 'arm.stl', { size: 80_000_000, picture: true, light })] });
    const { wrapper } = await visit({ 'GET /s/s3cret/data': heavy([]) });
    expect(wrapper.find('.viewer').exists()).toBe(false);
    expect(wrapper.get('.object img').attributes('src')).toBe('/s/s3cret/picture/f2');
    wrapper.unmount();
    vi.resetModules();
    const { wrapper: other } = await visit({ 'GET /s/s3cret/data': heavy([0]) });
    expect(other.get('.viewer').attributes('data-light')).toBe('/s/s3cret/light/f2?plate=0');
  });

  it.each([
    ['one file', 'Download arm.stl', 'files/f2'],
    ['everything', 'Download everything', 'all'],
  ])('downloads %s once the server said that it can be had', async (_, name, path) => {
    const addresses = followed();
    let there = false;
    const { wrapper, requests } = await visit({
      'GET /s/s3cret/data': VIEW,
      [`GET /s/s3cret/${path}`]: () => (there ? undefined : fail(404, 'file_missing')),
    });
    const link = wrapper.findAll('a').find((one) => (one.attributes('aria-label') ?? one.text()) === name);
    await link?.trigger('click');
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toContain('This download did not work.');
    expect(addresses).toEqual([]);
    there = true;
    await link?.trigger('click');
    await flushPromises();
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
    expect(addresses).toEqual([`/s/s3cret/${path}`]);
    // Asking is not a download, which the owner of the link may have limited.
    expect(requests.slice(1).map(({ query }) => query.get('view'))).toEqual(['1', '1']);
    await link?.trigger('click', { metaKey: true });
    expect(requests).toHaveLength(3);
  });

  it('leaves the whole screen with the way back of the phone', async () => {
    const { wrapper } = await visit({ 'GET /s/s3cret/data': VIEW });
    const viewer = () => wrapper.get('.viewer').attributes('data-large');
    await wrapper.get('.viewer').trigger('dblclick');
    expect([viewer(), window.history.state]).toEqual(['true', { large: true }]);
    window.dispatchEvent(new PopStateEvent('popstate'));
    await flushPromises();
    expect(viewer()).toBe('false');
    // With its own button, the page leaves nothing behind in the history.
    const back = vi.spyOn(window.history, 'back').mockImplementation(() => undefined);
    await wrapper.get('.viewer').trigger('dblclick');
    await wrapper.get('.viewer').trigger('dblclick');
    expect(viewer()).toBe('false');
    expect(back).toHaveBeenCalledOnce();
  });

  it('asks for the password, then sends the key with every request', async () => {
    let right = false;
    // Each item has a key of its own: an address stays in the history of the browser.
    const LOCKED = {
      ...VIEW,
      files: VIEW.files.map((one) => ({ ...one, key: `${one.id}.key` })),
      photos: VIEW.photos.map((one) => ({ ...one, key: `${one.id}.key` })),
      key: 'all.key',
    };
    const { wrapper, requests } = await visit({
      'GET /s/s3cret/data': () => (right ? LOCKED : fail(401, 'password_required')),
      'POST /s/s3cret/unlock': (body: unknown) => {
        right = (body as { password: string }).password === 'sesame';
        return right ? { key: '12.ab' } : fail(403, 'wrong_password');
      },
    });
    expect(wrapper.get('h1').text()).toBe('This link is protected');
    for (const password of ['wrong', 'sesame']) {
      await wrapper.get('input').setValue(password);
      await wrapper.get('form').trigger('submit');
      await flushPromises();
      if (!right) expect(wrapper.get('[role="alert"]').text()).not.toBe('');
    }
    expect(wrapper.get('h1').text()).toBe('Camera mount');
    expect(wrapper.get('a[aria-label="Download arm.stl"]').attributes('href')).toBe('/s/s3cret/files/f2?key=f2.key');
    expect(wrapper.html()).toContain('/s/s3cret/photo/ph1?key=ph1.key');
    expect(requests).toHaveLength(4);
    // The key of the whole page goes with requests, never in an address.
    expect(requests.at(-1)?.headers.get('x-share-key')).toBe('12.ab');
    expect(wrapper.html()).not.toContain('12.ab');
  });

  it('can try again when the server does not answer', async () => {
    let up = false;
    const { wrapper } = await visit({
      'GET /s/s3cret/data': () => (up ? VIEW : new Response('Bad gateway', { status: 502 })),
    });
    expect(wrapper.get('h1').text()).toBe('The page does not answer');
    up = true;
    await click('Try again');
    expect(wrapper.get('h1').text()).toBe('Camera mount');
  });
});

const SHARE: Share = {
  id: 's1', project_id: 'p1', project: 'Camera mount', file_name: null, number: null, name: 'For Bob',
  created_at: '2026-12-21T18:00:00Z', expires_at: '2027-01-20T18:00:00Z', has_password: true,
  downloads: 2, max_downloads: 5, extras: true, works: true,
};
const PROJECT = {
  id: 'p1',
  title: 'Camera mount',
  files: [
    { id: 'arm', name: 'arm.stl', cleaned: true, versions: [{ number: 1, details: { personal: ['author'] } }, { number: 2 }] },
    { id: 'plan', name: 'plan.pdf', cleaned: false, versions: [{ number: 1 }] },
  ],
} as Project;

describe('sharing', () => {
  const dialog = () => page.get('[role="dialog"]');
  async function ask(more = {}, address?: string) {
    const requests = serve({
      'GET /projects/p1/shares': [SHARE],
      'POST /projects/p1/shares': { share: SHARE, path: '/s/s3cret' },
      'DELETE /projects/p1/shares/s1': undefined,
    });
    const pinia = createPinia();
    setActivePinia(pinia);
    if (address) useSession().publicAddress = address;
    const chosen = { file: PROJECT.files[0], version: { number: 2 } };
    const props = { project: PROJECT, chosen, open: false, ...more };
    const wrapper = mount(ShareDialog as never, { 
      props, global: { plugins: [pinia, router] }, attachTo: document.body,
    } as never);
    await wrapper.setProps({ open: true } as never);
    await flushPromises();
    return requests;
  }

  it('uses the public address, also from home', async () => {
    await ask({}, 'https://prints.example.com');
    await dialog().get('form').trigger('submit');
    await flushPromises();
    expect(dialog().get('textarea').element.value).toBe('https://prints.example.com/s/s3cret');
    expect(dialog().text()).not.toContain('only works on your network');
  });

  it('says what leaves, then shows the address once', async () => {
    const requests = await ask();
    expect(dialog().text()).toContain('Never shown: accounts, dates');
    // One sentence: "all are clean" next to "these are not" would say both.
    expect(dialog().text()).toContain('Files are given without personal information, except these: plan.pdf.');
    expect(dialog().text()).not.toContain('without personal information.');
    await dialog().get('form').trigger('submit');
    await flushPromises();
    expect(requests.find(({ route }) => route.startsWith('POST'))?.body).toEqual({
      version: null, name: '', days: 30, password: null, max_downloads: null, extras: true,
    });
    expect(dialog().get('textarea').element.value).toBe(`${window.location.origin}/s/s3cret`);
    // The tests run on this device.
    expect(dialog().text()).toContain('only works on your network');
  });

  it.each<[object, number, string[]]>([
    [{}, 2, []],
    [{}, 1, ['A file names its author, and the copies do not.']],
    [{ designer: 'Marie', license: 'reserved' }, 1, [
      'The author, the licence and the page that you gave are shown too.',
      'does not seem to let you give the files: all rights reserved',
    ]],
    [{ license: 'Standard Digital File License' }, 2, [
      'The author, the licence and the page that you gave are shown too.',
      'does not seem to let you give the files: Standard Digital File License',
    ]],
  ])('says what a licence asks: %o, version %i', async (credit, number, said) => {
    const [arm] = PROJECT.files;
    const files = [{ ...arm, versions: arm?.versions.filter((one) => one.number === number) }];
    await ask({ project: { ...PROJECT, ...credit, files } });
    const every = [
      'A file names its author, and the copies do not.',
      'The author, the licence and the page that you gave are shown too.',
      'does not seem to let you give the files',
    ];
    for (const text of said) expect(dialog().text()).toContain(text);
    expect(every.filter((text) => dialog().text().includes(text))).toHaveLength(said.length);
  });

  it('can share one version, with conditions', async () => {
    const requests = await ask();
    const [what, days] = dialog().findAll('select');
    await what?.setValue('version');
    await days?.setValue('never');
    expect(dialog().text()).not.toContain('plan.pdf');
    const [password, most, name] = dialog().findAll('details input');
    await password?.setValue('sesame');
    await most?.setValue('3');
    await name?.setValue('Bob');
    await dialog().get('form').trigger('submit');
    await flushPromises();
    expect(requests.find(({ route }) => route.startsWith('POST'))?.body).toEqual({
      version: { file_id: 'arm', number: 2 }, name: 'Bob', days: null, password: 'sesame', max_downloads: 3, extras: true,
    });
  });

  it.each<['off' | 'unset' | 'on', 'admin' | 'member', string]>([
    ['unset', 'admin', 'Those that are there still work. Allow public sharing'],
    ['off', 'member', 'No link works until an administrator allows it again.'],
    ['on', 'admin', ''],
  ])('says what became of the links when sharing is %s, to a %s', async (sharing, role, says) => {
    serve({ 'GET /shares': [SHARE] });
    const wrapper = await open(SharesPage, { role });
    useSession().sharing = sharing;
    await flushPromises();
    expect(wrapper.find('.notice').exists()).toBe(!!says);
    if (says) expect(wrapper.get('.notice').text()).toContain(says);
    expect(wrapper.find('.notice a').exists()).toBe(role === 'admin' && !!says);
    // They can still be withdrawn.
    expect(wrapper.text()).toContain('Withdraw');
  });

  it('lists every link and withdraws one', async () => {
    let shares = [SHARE, { ...SHARE, id: 's2', name: '', file_name: 'arm.stl', number: 2, works: false, max_downloads: null }];
    const requests = serve({
      'GET /shares': () => shares,
      'DELETE /projects/p1/shares/s1': () => {
        shares = shares.slice(1);
      },
    });
    const wrapper = await open(SharesPage);
    expect(wrapper.text()).toMatch(/For Bob.*with a password, 2 of 5 downloads/);
    expect(wrapper.text()).toMatch(/arm\.stl, v2.*does not work any more/);
    await agree(requests, () => click('Withdraw the link: For Bob'), 'Withdraw the link For Bob?', 'Withdraw');
    expect(requests.map(({ route }) => route)).toContain('DELETE /projects/p1/shares/s1');
    expect(wrapper.text()).not.toContain('For Bob');
  });

  it.each([
    ['localhost', true], ['192.168.1.20', true], ['172.20.0.3', true], ['nas', true], ['nas.local', true],
    ['[fd12::1]', true], ['172.40.0.3', false], ['prints.example.com', false], ['[2001:db8::1]', false],
  ])('knows whether %s only works at home', (name, local) => {
    expect(isLocal(name)).toBe(local);
  });
});

describe('search', () => {
  const hit = (more: Partial<SearchHit>): SearchHit => ({
    kind: 'project', project_id: 'p1', project: 'Camera mount', title: 'Camera mount', excerpt: '', file_id: null, object: null, cover: null, cover_framing: 50, ...more,
  });

  const FOUND = [hit({}), hit({ kind: 'file', title: 'arm.stl', excerpt: 'Stronger', file_id: 'arm', object: { file_id: 'arm', number: 2, plate: null, picture: { width: 8, height: 6, scale: 1, color: '#e8e6e0', side: 0, tag: 't2' } } })];

  it('shows everything that holds the words of the address', async () => {
    serve({ 'GET /search': FOUND });
    await router.push('/search?q=arm');
    const wrapper = await open(SearchView);
    expect(wrapper.get('[role="status"]').text()).toBe('2 results for "arm"');
    const links = wrapper.findAll('li a');
    expect(links.map((link) => link.attributes('href'))).toEqual(['/projects/p1', '/projects/p1?file=arm']);
    expect(links[1]?.text()).toContain('File of Camera mount');
    // Its picture, or an empty plate.
    expect(links[1]?.get('img').attributes('src')).toContain('/files/arm/versions/2/picture?tag=t2');
    expect(links[0]?.find('svg').exists()).toBe(true);
  });

  it('says where to type, and when nothing fits', async () => {
    const requests = serve({ 'GET /search': [] });
    await router.push('/search');
    const wrapper = await open(SearchView);
    expect(wrapper.text()).toContain('Type in the search bar at the top');
    expect(requests).toHaveLength(0);
    await router.push('/search?q=nothing');
    await flushPromises();
    expect(wrapper.text()).toContain('Nothing holds all these words: nothing');
  });

  async function openBox() {
    await router.push('/projects');
    const wrapper = await open(SearchBox);
    const input = wrapper.get('input');
    const type = async (text: string) => {
      await input.trigger('focus');
      await input.setValue(text);
    };
    const press = (key: string) => input.trigger('keydown', { key });
    const lines = () => wrapper.findAll('[role="option"]');
    const chosen = () => lines().map((one) => one.attributes('aria-selected')).indexOf('true');
    return { wrapper, input, type, press, lines, chosen };
  }

  it('finds while one types, from any page', async () => {
    const requests = serve({ 'GET /search': FOUND });
    const { wrapper, input, type, press, lines, chosen } = await openBox();
    await type('a');
    await type('arm');
    await vi.waitFor(() => expect(lines()).toHaveLength(3));
    // Once for the last word, not for each letter.
    expect(requests).toHaveLength(1);
    expect(input.attributes('aria-expanded')).toBe('true');
    expect(lines()[2]?.text()).toBe('Show the 2 results');
    await press('ArrowDown');
    await press('ArrowDown');
    expect(chosen()).toBe(1);
    expect(input.attributes('aria-activedescendant')).toBe(lines()[1]?.attributes('id'));
    for (const at of [2, -1, 0]) {
      await press('ArrowDown');
      expect(chosen()).toBe(at);
    }
    await press('ArrowUp');
    expect(chosen()).toBe(-1);
    await press('ArrowUp');
    await press('ArrowUp');
    const push = vi.spyOn(router, 'push').mockResolvedValue(undefined);
    await wrapper.get('form').trigger('submit');
    expect(push).toHaveBeenLastCalledWith({ path: '/projects/p1', query: { file: 'arm' } });
    push.mockRestore();
  });

  it('leads to the page of results with Enter, which keeps the words', async () => {
    serve({ 'GET /search': [] });
    const { wrapper, input, type } = await openBox();
    await type('  arm ');
    await wrapper.get('form').trigger('submit');
    await flushPromises();
    expect(router.currentRoute.value.fullPath).toBe('/search?q=arm');
    expect(input.element.value).toBe('arm');
    await router.push('/projects');
    await flushPromises();
    expect(input.element.value).toBe('');
  });

  it('keeps what is typed before the first page is there', async () => {
    serve({ 'GET /search': [] });
    const early = createRouter({ history: createMemoryHistory(), routes: router.getRoutes() });
    const pinia = createPinia();
    setActivePinia(pinia);
    const wrapper = mount(SearchBox, { global: { plugins: [pinia, early] }, attachTo: document.body });
    const input = wrapper.get('input');
    await input.setValue('arm');
    await early.push('/projects');
    await flushPromises();
    expect(input.element.value).toBe('arm');
    await early.push('/prints');
    await flushPromises();
    expect(input.element.value).toBe('');
    wrapper.unmount();
  });

  it('says when nothing fits, and closes with Escape', async () => {
    serve({ 'GET /search': [] });
    const { wrapper, input, type, press } = await openBox();
    await type('nothing');
    await vi.waitFor(() => expect(wrapper.get('[role="status"]').text()).toBe('Nothing holds all these words.'));
    expect(input.attributes('aria-expanded')).toBe('false');
    await press('Escape');
    expect(wrapper.get('[role="status"]').text()).toBe('');
  });

  it('unfolds on a small screen, then gives the header back', async () => {
    serve({});
    const { wrapper, input } = await openBox();
    const magnifier = wrapper.findAll('button').find((one) => one.attributes('aria-label') === 'Search');
    await magnifier?.trigger('click');
    await flushPromises();
    expect(wrapper.find('form.unfolded').exists()).toBe(true);
    expect(document.activeElement).toBe(input.element);
    await wrapper.get('.cancel').trigger('click');
    await flushPromises();
    expect(wrapper.find('form.unfolded').exists()).toBe(false);
    expect(document.activeElement).toBe(magnifier?.element);
  });
});

describe('import', () => {
  const FOLDER: ImportFolder = {
    name: 'Old mounts', title: 'Old mounts', files: [{ name: 'arm.stl', versions: 2 }],
    notes: 1, photos: 0, size: 3_000_000, exported: false, missing: [], job: null, newer: false, beyond: 0,
  };

  it('shows what a folder becomes, then follows the import', async () => {
    const job = { state: 'done', done: 3, total: 3, project_id: 'p1', error: null, left: ['fake.stl'], changed: [], beyond: 0 };
    let folders = [FOLDER];
    const requests = serve({
      'GET /imports': () => folders,
      'POST /imports': () => {
        folders = [{ ...FOLDER, job } as ImportFolder];
        return folders[0];
      },
    });
    const wrapper = await open(ImportPage);
    expect(wrapper.text()).toContain('1 file, 1 note, 3 MB');
    await click('Import Old mounts');
    const dialog = page.get('[role="dialog"]');
    expect(dialog.text()).toContain('arm.stl (2 versions)');
    await dialog.get('input').setValue('Mounts');
    await dialog.get('form').trigger('submit');
    await flushPromises();
    expect(requests.find(({ route }) => route === 'POST /imports')?.body).toEqual({
      name: 'Old mounts', title: 'Mounts', remove: false,
    });
    expect(wrapper.text()).toContain('Imported.');
    expect(wrapper.text()).toContain('fake.stl');
    expect(wrapper.get('a').attributes('href')).toBe('/projects/p1');
    expect(wrapper.find('.warning').exists()).toBe(false);
  });

  it('says how many files would stay, then how many did', async () => {
    const job = { state: 'running', done: 0, total: 5000, project_id: null, error: null, left: [], changed: [], beyond: 340 };
    let folders = [{ ...FOLDER, beyond: 340 }];
    serve({ 'GET /imports': () => folders });
    const wrapper = await open(ImportPage);
    const warnings = () => wrapper.findAll('.warning').map((one) => one.text());
    const before = 'Too many files for one project. 340 files would stay in "_import": divide the folder before you start.';
    expect(warnings()).toEqual([before]);
    await click('Import Old mounts');
    expect(page.get('[role="dialog"]').text()).toContain(before);

    folders = [{ ...FOLDER, beyond: 340, job } as ImportFolder];
    await click('Refresh');
    expect(warnings()).toEqual([before]);

    // The originals were erased, and what stayed fits in another project.
    folders = [{ ...FOLDER, beyond: 0, job: { ...job, state: 'done', beyond: 1 } } as ImportFolder];
    await click('Refresh');
    expect(warnings()).toEqual([
      '1 file was not imported, because there were too many for one project. It is still in "_import".',
    ]);
  });

  it('names what is not as it was exported', async () => {
    const job = {
      state: 'done', done: 1, total: 1, project_id: 'p1', error: null, left: [], changed: ['arm.stl/v001_arm.stl'], beyond: 0,
    } as const;
    serve({
      'GET /imports': [{ ...FOLDER, exported: true, missing: ['arm.stl/v002_arm.stl'], job }] as unknown as ImportFolder[],
    });
    const wrapper = await open(ImportPage);
    expect(wrapper.findAll('.warning').map((one) => one.text())).toEqual([
      'In the export, but not in this folder: arm.stl/v002_arm.stl',
      'Imported, but no longer what was exported. Open them to check, their originals stay in "_import": arm.stl/v001_arm.stl',
    ]);
  });

  it('leaves alone what a newer Slicebook exported', async () => {
    serve({ 'GET /imports': [{ ...FOLDER, files: [], notes: 0, size: 0, exported: true, newer: true }] });
    const wrapper = await open(ImportPage);
    expect(wrapper.get('.warning').text()).toContain('exported by a newer Slicebook');
    expect(wrapper.text()).not.toContain('no file');
    expect(wrapper.findAll('button').map((one) => one.text())).toEqual(['Refresh']);
  });
});
