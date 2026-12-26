// The files of the pretend browser cannot be sent, those of Node can.
// @ts-expect-error - the types of Node are not loaded, so that the interface never uses them
import { Blob as SendableBlob } from 'node:buffer';

import { DOMWrapper, flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiFailure, type Project, type ProjectFile } from '@/api/client';
import { sendFile } from '@/api/upload';
import { render } from '@/markdown';
import { redraw } from '@/photo';
import { router } from '@/router';
import NotesSection from '@/views/project/NotesSection.vue';
import { useSession } from '@/stores/session';
import LibraryView from '@/views/LibraryView.vue';
import TrashView from '@/views/TrashView.vue';
import FileList from '@/views/project/FileList.vue';
import ProjectView from '@/views/project/ProjectView.vue';

import { agree, EMPTY, fail, followed, NOBODY, open, serve, signedIn, TAKEN } from './server';

const Blob = SendableBlob as typeof globalThis.Blob;
const file = (name: string) => Object.assign(new Blob(['solid']), { name }) as File;

// Objects have tests of their own: objects.test.ts.
vi.mock('@/three/read', () => ({ formatOf: () => undefined }));

const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');

const version = (number: number, more = {}) => ({
  number,
  size: 1_200_000,
  sha256: `hash-${number}`,
  sent_as: null,
  comment: `Change ${number}`,
  created_at: '2026-12-21T18:00:00Z',
  author: 'owner',
  analysis: 'none' as const,
  details: null,
  shape: null,
  picture: null,
  light: [], cost: null, side: 0,
  sources: [],
  ...more,
});
const ARM: ProjectFile = {
  id: 'arm',
  name: 'arm.stl',
  role: 'mesh',
  color: null,
  cleaned: true, good: null, quantity: 1, yields: 1,
  versions: [version(1), version(2)],
};
const PLATE: ProjectFile = { id: 'plate', name: 'plate.gcode', role: 'sliced', color: null, cleaned: true, good: null, quantity: 1, yields: 1, versions: [version(1)] };
const NOTE = {
  id: 'n1',
  title: 'Assembly',
  content: 'Glue it',
  revision: 3,
  updated_at: '2026-12-21T18:00:00Z',
  older: 0,
};
const PROJECT: Project = {
  id: 'p1',
  title: 'Camera mount',
  description: 'Print it flat',
  status: 'active',
  role: 'owner',
  tags: ['camera', 'petg'],
  cover: null,
  folder: 'camera-mount',
  ...NOBODY, size: TAKEN,
  created_at: '2026-12-21T18:00:00Z',
  updated_at: '2026-12-21T18:00:00Z',
  files: [ARM, PLATE],
  notes: [NOTE],
  photos: [{ id: 'ph1', caption: 'Front', width: 800, height: 600, framing: 50, print_id: null }],
  links: [{ id: 'l1', title: 'Screw', url: 'https://example.com/screw' }], hardware: [], complete: EMPTY, made: null, planned: [],
  prints: [],
  members: [
    { user_id: 'owner-id', username: 'owner', role: 'owner' },
    { user_id: 'bob-id', username: 'bob', role: 'viewer' },
  ],
};
const summary = (id: string, more = {}) => ({
  id,
  title: id,
  status: 'active',
  role: 'owner',
  created_at: '2026-12-21T18:00:00Z',
  updated_at: '2026-12-21T18:00:00Z',
  tags: [],
  files: 0,
  version: null,
  cover: null,
  object: null,
  ...more,
});

/** Reading a file takes a moment, and more on a busy machine. */
const PATIENCE = { timeout: 4000 };

type Place = Pick<DOMWrapper<Element>, 'findAll'>;

async function click(text: string, where: Place = page, selector = 'button, [role="menuitem"]') {
  const button = where
    .findAll(selector)
    .find((one) => (one.attributes('aria-label') ?? one.text()) === text);
  if (!button) throw new Error(`no button "${text}"`);
  await button.trigger('click');
  await flushPromises();
}

/** Choose something behind three dots. */
async function choose(menu: string, item: string): Promise<void> {
  const trigger = page.findAll('button').find((one) => one.attributes('aria-label') === menu);
  if (!trigger) throw new Error(`no menu "${menu}"`);
  await trigger.trigger('keydown', { key: 'Enter' });
  await flushPromises();
  await click(item, page, '[role="menuitem"]');
}

async function submit(...values: string[]): Promise<void> {
  const form = dialog().get('form');
  const inputs = form.findAll('input:not([type="file"]), textarea');
  for (const [index, value] of values.entries()) await inputs[index]?.setValue(value);
  await form.trigger('submit');
  await flushPromises();
}

/** Give files to a file input, which scripts cannot do in a browser. */
async function pick(input: Pick<DOMWrapper<Element>, 'element' | 'trigger'>, ...files: File[]): Promise<void> {
  Object.defineProperty(input.element, 'files', { value: files, configurable: true });
  await input.trigger('change');
  await flushPromises();
}

async function openProject(routes = {}, project: Partial<Project> = {}, account = {}) {
  const requests = serve({
    'GET /projects/p1': { ...PROJECT, ...project },
    // Nothing that is sent is there already.
    'GET /projects/p1/uploads/u1/copy': null,
    ...routes,
  });
  await router.push('/projects/p1');
  const wrapper = await open(ProjectView, account);
  return { wrapper, requests };
}

describe('library', () => {
  const list = (wrapper: VueWrapper, label: string) => {
    const found = wrapper.findAll('label').find((one) => one.text() === label);
    return wrapper.get<HTMLSelectElement>(`#${found?.attributes('for')}`);
  };

  it('shows every project but the archived ones', async () => {
    serve({
      'GET /projects': [
        summary('Mount', { files: 1, version: 3, cover: 'ph1', cover_framing: 10 }),
        summary('Drawer', { files: 2, status: 'done' }),
        summary('Old', { status: 'archived' }),
      ],
    });
    const wrapper = await open(LibraryView);
    const cards = () => wrapper.findAll('li').map((card) => card.text());
    expect(cards()).toEqual(['Mountv3, in progress', 'Drawer2 files, done']);
    expect(wrapper.get('li img').attributes('src')).toBe('/api/v1/projects/Mount/photos/ph1/preview');
    expect(wrapper.get('li img').attributes('style')).toContain('object-position: 10% 10%');
    await wrapper.get('select').setValue('archived');
    expect(cards()).toEqual(['Oldno file, archived']);
    await wrapper.get('select').setValue('idea');
    expect(wrapper.text()).toContain('No project here.');
  });

  it('keeps the projects that have a tag', async () => {
    serve({ 'GET /projects': [summary('Mount', { tags: ['camera'] }), summary('Drawer')] });
    await router.push('/projects?tag=camera');
    const wrapper = await open(LibraryView);
    expect(wrapper.findAll('li').map((card) => card.text())).toEqual(['Mountno file, in progress']);
    expect(list(wrapper, 'Tag').element.value).toBe('camera');
    await router.push('/projects');
    await flushPromises();
    expect(wrapper.findAll('li')).toHaveLength(2);
    expect(list(wrapper, 'Tag').element.value).toBe('');
  });

  it('proposes the tags of the projects in sight', async () => {
    serve({
      'GET /projects': [
        summary('Mount', { tags: ['petg', 'camera'] }), summary('Drawer', { tags: ['petg'] }),
        summary('Old', { status: 'archived', tags: ['lamp'] }),
      ],
    });
    await router.push('/projects');
    const wrapper = await open(LibraryView);
    const names = () => list(wrapper, 'Tag').findAll('option').map((one) => one.text());
    expect(names()).toEqual(['All tags', 'camera (1)', 'petg (2)']);
    await list(wrapper, 'Tag').setValue('camera');
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ tag: 'camera' });
    expect(wrapper.findAll('li')).toHaveLength(1);
    // Nothing is archived with it: the way out is next to the answer.
    await list(wrapper, 'Projects shown').setValue('archived');
    expect(names()).toEqual(['All tags', 'camera (0)', 'lamp (1)']);
    expect(wrapper.text()).toContain('No project here.');
    await click('See all projects');
    expect(wrapper.findAll('li')).toHaveLength(2);
    expect(router.currentRoute.value.query).toEqual({});
  });

  it('keeps the order that someone chose', async () => {
    serve({
      'GET /projects': [
        summary('Part 10', { created_at: '2026-12-01T10:00:00Z', updated_at: '2026-12-20T10:00:00Z' }),
        summary('Part 2', { created_at: '2026-12-03T10:00:00Z', updated_at: '2026-12-10T10:00:00Z' }),
        summary('eclair', { created_at: '2026-12-02T10:00:00Z', updated_at: '2026-12-15T10:00:00Z' }),
      ],
    });
    await router.push('/projects');
    const first = await open(LibraryView);
    const titles = (wrapper: typeof first) => wrapper.findAll('li strong').map((one) => one.text());
    expect(titles(first)).toEqual(['Part 10', 'eclair', 'Part 2']);
    // Nobody wrote a tag: there is no list of them.
    expect(first.findAll('select')).toHaveLength(2);
    await list(first, 'Order').setValue('created');
    expect(titles(first)).toEqual(['Part 2', 'eclair', 'Part 10']);
    await list(first, 'Order').setValue('name');
    expect(titles(first)).toEqual(['eclair', 'Part 2', 'Part 10']);
    first.unmount();
    expect(titles(await open(LibraryView))).toEqual(['eclair', 'Part 2', 'Part 10']);
  });

  it('puts the largest first, and says what each one takes', async () => {
    const requests = serve({
      'GET /projects': [summary('Mount', { files: 1, version: 3 }), summary('Lamp', { files: 2 }), summary('Idea')],
      'GET /projects/sizes': { Mount: 12_300, Lamp: 148_200_000 },
    });
    await router.push('/projects');
    const first = await open(LibraryView);
    const cards = (wrapper: typeof first) => wrapper.findAll('li').map((card) => card.text());
    expect(cards(first)).toEqual(['Mountv3, in progress', 'Lamp2 files, in progress', 'Ideano file, in progress']);
    // The server only looks at its disk when someone asks.
    expect(requests.map(({ route }) => route)).not.toContain('GET /projects/sizes');
    await list(first, 'Order').setValue('size');
    await flushPromises();
    const largest = ['Lamp2 files, 148.2 MB, in progress', 'Mountv3, 12 kB, in progress', 'Ideano file, 0 byte, in progress'];
    expect(cards(first)).toEqual(largest);
    first.unmount();
    expect(cards(await open(LibraryView))).toEqual(largest);
  });

  it('keeps the projects on screen when nobody can say what they take', async () => {
    serve({ 'GET /projects': [summary('Mount')], 'GET /projects/sizes': fail(503, 'unavailable') });
    localStorage.setItem('slicebook.order', 'size');
    const wrapper = await open(LibraryView);
    expect(wrapper.findAll('li').map((card) => card.text())).toEqual(['Mountno file, in progress']);
    expect(wrapper.text()).toContain('its database does not respond');
  });

  it('starts with a project, then opens it', async () => {
    const requests = serve({ 'GET /projects': [], 'POST /projects': PROJECT, 'GET /projects/p1': PROJECT });
    const push = vi.spyOn(router, 'push');
    await open(LibraryView);
    expect(page.text()).toContain('Invite someone');
    await click('New project');
    await submit('Camera mount', 'Print it flat', ' camera, petg ,');
    expect(requests.at(-1)?.body).toEqual({
      title: 'Camera mount',
      description: 'Print it flat',
      status: 'active',
      tags: ['camera', 'petg'],
      designer: '',
      license: '',
      origin: '',
    });
    expect(push).toHaveBeenCalledWith('/projects/p1');
  });

  it.each<['admin' | 'member', string[]]>([
    ['admin', ['Import folders', 'Trash']],
    ['member', ['Trash']],
  ])('keeps what one rarely needs in a menu, for a %s', async (role, names) => {
    serve({ 'GET /projects': [] });
    const push = vi.spyOn(router, 'push');
    const wrapper = await open(LibraryView, { role });
    await wrapper.get('[aria-label="Actions on projects"]').trigger('click');
    const items = () => page.findAll('[role="menuitem"]');
    await vi.waitFor(() => expect(items().map((one) => one.text())).toEqual(names), PATIENCE);
    await items().at(-1)?.trigger('click');
    expect(push).toHaveBeenLastCalledWith('/trash');
  });

  it('offers a viewer nothing to create', async () => {
    serve({ 'GET /projects': [] });
    const wrapper = await open(LibraryView, { role: 'viewer' });
    expect(wrapper.text()).toContain('Projects shared with you will appear here.');
    expect(wrapper.find('button').exists()).toBe(false);
  });
});

describe('project', () => {
  it.each([
    ['nobody else has an account', true, 1, false],
    ['someone could be let in', false, 1, true],
    ['someone is in it', true, 2, true],
  ])('speaks of other people when there are some: %s', async (_, alone, count, offered) => {
    await openProject({}, { members: PROJECT.members.slice(0, count) });
    useSession().apply({ ...signedIn(), alone });
    await page.get('[aria-label="Project actions"]').trigger('keydown', { key: 'Enter' });
    await vi.waitFor(() => expect(page.find('[role="menuitem"]').exists()).toBe(true), PATIENCE);
    const names = page.findAll('[role="menuitem"]').map((one) => one.text());
    expect(names.includes('People')).toBe(offered);
    expect(names).toContain('Export (zip)');
  });

  it('shows the current version of the first file, then any other', async () => {
    const { wrapper } = await openProject();
    expect(wrapper.get('h2').text()).toBe('arm.stl, v2');
    expect(wrapper.text()).toContain('1.2 MB');
    await wrapper.findAll('ol button')[0]?.trigger('click');
    expect(wrapper.get('h2').text()).toBe('arm.stl, v1');
    const other = wrapper.findAll('button').find((one) => one.text().startsWith('plate.gcode'));
    await other?.trigger('click');
    expect(wrapper.get('h2').text()).toBe('plate.gcode, v1');
    // For a printer, not for a slicer.
    const download = wrapper.get('a[href*="/content"]').attributes('href');
    expect(download).toBe('/api/v1/projects/p1/files/plate/versions/1/content');
    expect(wrapper.text()).not.toContain('Open in');
  });

  it('follows the address to another file, and to another project', async () => {
    const other = { ...PROJECT, id: 'p2', title: 'Drawer', files: [{ ...ARM, id: 'box', name: 'box.stl' }] };
    const { wrapper } = await openProject({ 'GET /projects/p2': other });
    const shown = () => wrapper.get('.panel h2').text();
    expect(shown()).toContain('arm.stl');
    // A search from the page itself leads here.
    await router.push('/projects/p1?file=plate');
    await flushPromises();
    expect(shown()).toContain('plate.gcode');
    await router.push('/projects/p2?file=box');
    await flushPromises();
    expect(wrapper.get('h1').text()).toBe('Drawer');
    expect(shown()).toContain('box.stl');
    // What is chosen is in the address, for when the page is loaded again.
    await router.push('/projects/p1');
    await flushPromises();
    expect(shown()).toContain('arm.stl');
    const row = wrapper.findAll('.list button').find((one) => one.text().includes('plate.gcode'));
    await row?.trigger('click');
    await flushPromises();
    expect(router.currentRoute.value.query.file).toBe('plate');
  });

  it('never shows a project that someone has left', async () => {
    let answer: (late: Response) => void = () => undefined;
    const late = new Promise<Response>((done) => (answer = done));
    serve({ 'GET /projects/p1': PROJECT, 'GET /projects/p2': { ...PROJECT, id: 'p2', title: 'Drawer' } });
    const pretend = vi.mocked(globalThis.fetch).getMockImplementation();
    vi.mocked(globalThis.fetch).mockImplementation((input, options) => {
      const { url } = input as Request;
      return url.endsWith('/projects/p1') ? late : (pretend as typeof fetch)(input, options);
    });
    await router.push('/projects/p1');
    const wrapper = await open(ProjectView);
    await router.push('/projects/p2');
    await flushPromises();
    answer(Response.json(PROJECT));
    await flushPromises();
    expect(wrapper.get('h1').text()).toBe('Drawer');
  });

  it('says when two versions are the same file', async () => {
    const versions = [version(1), version(2, { sha256: 'hash-1' })];
    const { wrapper } = await openProject({}, { files: [{ ...ARM, versions }] });
    expect(wrapper.text()).toContain('same as v1');
  });

  it('explains a project that is not there', async () => {
    const { wrapper } = await openProject({ 'GET /projects/p1': fail(404, 'not_found') });
    expect(wrapper.text()).toContain('This project cannot be shown');
  });

  it('lets a viewer look, and nothing else', async () => {
    const { wrapper } = await openProject({}, { role: 'viewer' });
    const names = wrapper.findAll('button').map((one) => one.attributes('aria-label') ?? one.text());
    expect(names).not.toContain('Add a version');
    expect(names).not.toContain('New note');
    expect(names).not.toContain('Actions on arm.stl');
    expect([wrapper.get('.about > p').text(), wrapper.find('.about select').exists()]).toEqual(['in progress', false]);
    await choose('Project actions', 'People');
    expect(dialog().find('form').exists()).toBe(false);
  });

  it('changes its status where it is read', async () => {
    let answer: unknown;
    const { wrapper, requests } = await openProject({ 'PATCH /projects/p1': () => answer });
    const status = wrapper.get<HTMLSelectElement>('.about select');
    expect(wrapper.get('.about label').text()).toBe('Status');
    expect([status.element.value, status.findAll('option').map((one) => one.text())]).toEqual(['active', ['Idea', 'In progress', 'Done', 'Archived']]);
    answer = { ...PROJECT, status: 'done' };
    await status.setValue('done');
    await flushPromises();
    expect(requests.at(-1)).toMatchObject({ route: 'PATCH /projects/p1', body: { status: 'done' } });
    expect([status.element.value, wrapper.find('.about [role="alert"]').exists()]).toEqual(['done', false]);
    // It never says what the server did not keep.
    answer = fail(503, 'unavailable');
    await status.setValue('idea');
    await flushPromises();
    expect(wrapper.get('.about [role="alert"]').text()).not.toBe('');
    expect(status.element.value).toBe('done');
  });

  it('keeps the status of a project out of the next one', async () => {
    const late = () => {
      let answer: (value: unknown) => void = () => undefined;
      return { promise: new Promise((done) => (answer = done)), answer: (value: unknown) => answer(value) };
    };
    const [saved, next] = [late(), late()];
    const { wrapper } = await openProject({ 'PATCH /projects/p1': () => saved.promise, 'GET /projects/p2': () => next.promise });
    await wrapper.get('.about select').setValue('done');
    await router.push('/projects/p2');
    await flushPromises();
    saved.answer({ ...PROJECT, status: 'done' });
    await flushPromises();
    next.answer({ ...PROJECT, id: 'p2', title: 'Drawer' });
    await flushPromises();
    expect(wrapper.get('h1').text()).toBe('Drawer');
    expect(wrapper.get<HTMLSelectElement>('.about select').element.value).toBe('active');
  });

  it('is changed and deleted from its menu', async () => {
    const changed = { ...PROJECT, title: 'Mount' };
    const { wrapper, requests } = await openProject({
      'PATCH /projects/p1': changed,
      'DELETE /projects/p1': undefined,
      'GET /projects': [],
    });
    await choose('Project actions', 'Change the project');
    await submit('Mount');
    expect(wrapper.get('h1').text()).toBe('Mount');
    const replace = vi.spyOn(router, 'replace');
    await choose('Project actions', 'Delete the project');
    expect(dialog().text()).toContain('Delete Mount?');
    await click('Delete the project', dialog());
    expect(requests.map(({ route }) => route)).toContain('DELETE /projects/p1');
    expect(replace).toHaveBeenCalledWith('/projects');
  });

  it('changes files and versions', async () => {
    const { requests } = await openProject({
      'PATCH /projects/p1/files/arm': ARM,
      'PATCH /projects/p1/files/arm/versions/2': ARM,
      'POST /projects/p1/files/arm/versions/1/restore': fail(409, 'file_damaged'),
      'DELETE /projects/p1/files/arm/versions/1': undefined,
      'DELETE /projects/p1/files/arm': undefined,
    });
    await choose('Actions on arm.stl', 'Change the comment');
    await submit('Stronger');
    expect(requests.at(-2)?.body).toEqual({ comment: 'Stronger' });
    await choose('Actions on arm.stl', 'Change the file');
    await submit('elbow.stl');
    expect(requests.at(-2)?.body).toEqual({ name: 'elbow.stl', role: 'mesh', quantity: 1, yields: 1 });

    await page.findAll('ol button')[0]?.trigger('click');
    await choose('Actions on arm.stl', 'Restore this version');
    expect(page.text()).toContain('It was not restored.');
    await choose('Actions on arm.stl', 'Delete this version');
    await click('Delete', dialog());
    expect(requests.at(-2)?.route).toBe('DELETE /projects/p1/files/arm/versions/1');
    await choose('Actions on arm.stl', 'Delete the file');
    expect(dialog().text()).toContain('with its 2 versions');
    await click('Delete', dialog());
    expect(requests.at(-2)?.route).toBe('DELETE /projects/p1/files/arm');
  });
});

describe('downloading', () => {
  const CONTENT = '/projects/p1/files/plate/versions/1/content';
  const alert = () => page.get('[role="alert"]').text();

  it('stays on the page when the server cannot give the file', async () => {
    const addresses = followed();
    let answer = fail(404, 'file_missing');
    const { requests } = await openProject({ [`GET ${CONTENT}`]: () => answer }, { files: [PLATE] });
    const link = page.get(`a[href="/api/v1${CONTENT}"]`);
    await link.trigger('click');
    await flushPromises();
    expect(alert()).toContain('This file is not in the library any more.');
    expect(addresses).toEqual([]);

    answer = new Response('G', { status: 206 });
    await link.trigger('click');
    // A second click while the server is thinking asks for nothing more.
    expect(link.attributes('aria-busy')).toBe('true');
    await link.trigger('click');
    await flushPromises();
    expect(addresses).toEqual([`/api/v1${CONTENT}`]);
    expect(page.find('[role="alert"]').exists()).toBe(false);
    const asked = requests.filter(({ route }) => route === `GET ${CONTENT}`);
    // Not the whole file, which may be very large.
    expect(asked.map(({ headers }) => headers.get('range'))).toEqual(['bytes=0-0', 'bytes=0-0']);
  });

  it('leaves the other ways to follow a link to the browser', async () => {
    const { requests } = await openProject({}, { files: [PLATE] });
    const click = new MouseEvent('click', { ctrlKey: true, bubbles: true, cancelable: true });
    const stop = vi.fn((event: Event) => {
      expect(event.defaultPrevented).toBe(false);
      event.preventDefault();
    });
    document.addEventListener('click', stop, { once: true });
    page.get(`a[href="/api/v1${CONTENT}"]`).element.dispatchEvent(click);
    await flushPromises();
    expect(stop).toHaveBeenCalled();
    expect(requests.some(({ route }) => route === `GET ${CONTENT}`)).toBe(false);
  });

  it('exports a whole project, or says that a file is missing', async () => {
    const addresses = followed();
    const answers = [fail(404, 'file_missing'), fail(503, 'library_unavailable'), new Response('PK')];
    await openProject({ 'GET /projects/p1/export': () => answers.shift() });
    const exportAll = async () => {
      await page.get('[aria-label="Project actions"]').trigger('keydown', { key: 'Enter' });
      await vi.waitFor(() => expect(page.find('[role="menuitem"]').exists()).toBe(true), PATIENCE);
      await click('Export (zip)');
    };
    await exportAll();
    expect(alert()).toContain('The archive was not made: a file of this project is not in the library any more.');
    await exportAll();
    expect(alert()).toContain('The server cannot reach the library.');
    expect(addresses).toEqual([]);
    await exportAll();
    expect(addresses).toEqual(['/api/v1/projects/p1/export']);
    expect(page.find('[role="alert"]').exists()).toBe(false);
  });
});

describe('sharing', () => {
  const FILES = { 'GET /projects/p1/shares': [] };
  const secure = () => {
    const { location } = window;
    vi.stubGlobal('location', { ...location, protocol: 'https:', hostname: 'prints.example.com', href: location.href, origin: location.origin });
  };
  afterEach(() => vi.unstubAllGlobals());
  /** Where an administrator allowed it. */
  const openShared = async () => {
    await openProject(FILES);
    useSession().sharing = 'on';
    await flushPromises();
  };

  it.each<['admin' | 'member', string]>([
    ['admin', 'allow it in the settings of the server. Allow public sharing'],
    ['member', 'Ask an administrator to allow it'],
  ])('waits for an administrator to allow it: %s', async (role, says) => {
    secure();
    let sharing = 'unset';
    const session = () => ({ ...signedIn({ role }), sharing });
    await openProject({ ...FILES, 'GET /session': session }, {}, { role });
    const button = () => page.findAll('.actions button').find((one) => one.text() === 'Share');
    expect(button()?.classes()).toContain('muted');
    await click('Share');
    expect(dialog().text()).toContain('Sharing is not allowed for now');
    expect(dialog().text()).toContain(says);
    expect(dialog().find('a[href="/settings/server?allow=sharing"]').exists()).toBe(role === 'admin');
    expect(dialog().text()).not.toContain('Share on my network');
    await click('Got it', dialog());
    // Allowed since, on another device.
    sharing = 'on';
    await click('Share');
    expect(dialog().text()).toContain('Create a public link');
    expect(button()?.classes()).not.toContain('muted');
  });

  it('says why it is greyed over plain HTTP, and is still possible', async () => {
    await openShared();
    const button = page.findAll('.actions button').find((one) => one.text() === 'Share');
    expect(button?.classes()).toContain('muted');
    await click('Share');
    expect(dialog().text()).toContain('To share, move to HTTPS');
    await click('Got it', dialog());
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    await click('Share');
    await click('Share on my network', dialog());
    expect(dialog().text()).toContain('Create a public link');
  });

  it('is direct from home once the public address is known', async () => {
    await openShared();
    useSession().publicAddress = 'https://prints.example.com';
    await flushPromises();
    await click('Share');
    expect(dialog().text()).toContain('Create a public link');
  });

  it('is direct over HTTPS', async () => {
    secure();
    await openShared();
    await click('Share');
    expect(dialog().text()).toContain('Create a public link');
  });
});

describe('the files of a project', () => {
  const many = Array.from({ length: 9 }, (_, i) => ({ ...ARM, id: `f${i}`, name: `part_${i}.stl` }));

  it('stay in the same order, and say which one is shown', async () => {
    await openProject({}, { files: many });
    const list = page.get('section[aria-label="Files of the project"]');
    expect(list.get('h2').text()).toMatch(/^9 files, /);
    const current = () => list.findAll('li .file').map((one) => one.attributes('aria-current')).indexOf('true');
    expect(current()).toBe(0);
    await list.findAll('li .file')[3]?.trigger('click');
    expect(current()).toBe(3);
    expect(list.findAll('li')).toHaveLength(9);
    // A name goes to the next line after a sign.
    expect(list.findAll('strong .breakable > span').slice(0, 3).map((one) => one.text())).toEqual(['part_', '0.', 'stl']);
  });

  it('say what the whole project takes, and what it is made of', async () => {
    const size = {
      total: 148_350_020, files: 60_000_000, documents: 8_000_000, other_versions: 77_000_000, photos: 3_350_000, notes: 20, pictures: 0,
    };
    await openProject({}, { size });
    const title = page.get('section[aria-label="Files of the project"] h2');
    expect(title.text()).toBe('2 files, 148.4 MB');
    await title.get('button').trigger('click');
    await flushPromises();
    expect(dialog().text()).toContain('What is in the trash is not counted.');
    // The documents that go with it have a line of their own. What takes nothing has none.
    expect(dialog().findAll('dl > div').map((line) => [line.get('dt').text(), line.get('dd').text()])).toEqual([
      ['3D files', '60 MB'], ['Documents and others', '8 MB'], ['Other versions', '77 MB'],
      ['Photos', '3.4 MB'], ['Notes', '20 byte'], ['Total', '148.4 MB'],
    ]);
  });

  it('say how many plates and objects they hold', async () => {
    const plate = (number: number, ...objects: string[]) => ({
      number, name: '', seconds: null, grams: null, layers: null, objects, picture: false, filaments: [],
    });
    const holding = (id: string, ...plates: ReturnType<typeof plate>[]) => ({
      ...ARM, id, name: `${id}.3mf`,
      versions: [version(1, { details: { slicer: 'Orca', printer: null, nozzle: null, layer_height: null, bed: [], personal: [], plates } })],
    });
    const files = [ARM, holding('game', plate(1, 'a', 'b'), plate(2, 'c')), holding('lone', plate(1)), holding('one', plate(1, 'a'))];
    await openProject({}, { files: files as ProjectFile[] });
    const labels = page.findAll('.list li').map((one) => one.findAll('.label:not(.role)').map((label) => label.text()));
    expect(labels).toEqual([[], ['2 plates', '3 objects'], [], ['1 plate', '1 object']]);
  });

  it('can be limited to one role', async () => {
    const named = (name: string, role: ProjectFile['role']) => ({ ...ARM, id: name, name, role });
    const files = [named('a.stl', 'mesh'), named('b.3mf', 'mesh'), named('b.gcode.3mf', 'sliced'), named('b.sldprt', 'source')];
    await openProject({}, { files });
    const list = page.get('section[aria-label="Files of the project"]');
    const names = () => list.findAll('li strong').map((one) => one.text());
    const filter = list.get('select');
    expect(list.get('label').text()).toBe('Files shown');
    expect(list.findAll('.role').map((one) => one.text())).toEqual(['Mesh', 'Mesh', 'Sliced file', 'Source']);
    // Only what the project has, in the order that a print is made.
    expect(filter.findAll('option').map((one) => one.text())).toEqual(['All', 'Source (1)', 'Mesh (2)', 'Sliced file (1)']);
    await filter.setValue('mesh');
    expect(names()).toEqual(['a.stl', 'b.3mf']);
    await filter.setValue('source');
    expect(names()).toEqual(['b.sldprt']);
    // How many the project has does not depend on what is shown, nor does the file on screen.
    expect(list.get('h2').text()).toMatch(/^4 files, /);
    expect(page.get('h2').text()).toContain('a.stl');
    await filter.setValue('all');
    expect(names()).toHaveLength(4);
  });

  it('show again what is opened from elsewhere, and what is left', async () => {
    const project = { ...PROJECT, files: [ARM, PLATE] };
    const wrapper = mount(FileList, { props: { project, current: 'arm', editable: false } });
    const names = () => wrapper.findAll('li strong').map((one) => one.text());
    await wrapper.get('select').setValue('mesh');
    expect(names()).toEqual(['arm.stl']);
    await wrapper.setProps({ current: 'plate' });
    expect(names()).toEqual(['arm.stl', 'plate.gcode']);
    await wrapper.get('select').setValue('sliced');
    await wrapper.setProps({ project: { ...PROJECT, files: [ARM] }, current: 'arm' });
    expect(names()).toEqual(['arm.stl']);
    // One role only: there is nothing to choose.
    expect(wrapper.find('select').exists()).toBe(false);
  });

  it('are changed and deleted from the list', async () => {
    const { requests } = await openProject({ 'DELETE /projects/p1/files/plate': undefined });
    await choose('Change or delete plate.gcode', 'Delete the file');
    expect(dialog().text()).toContain('Delete plate.gcode?');
    await click('Delete', dialog());
    expect(requests.at(-2)?.route).toBe('DELETE /projects/p1/files/plate');
  });

  it('have no menu for someone who can only look', async () => {
    await openProject({}, { role: 'viewer' });
    expect(page.find('[aria-label="Change or delete arm.stl"]').exists()).toBe(false);
  });

  it('unfold on a phone', async () => {
    await openProject({}, { files: many });
    expect(page.find('ul.folded').exists()).toBe(true);
    await click('Show all 9 files');
    expect(page.find('ul.folded').exists()).toBe(false);
  });
});

describe('sending files', () => {
  const UPLOAD = { id: 'u1', size: 5, received: 0 };

  it('adds a version of the file on screen', async () => {
    const { requests } = await openProject({
      'POST /projects/p1/uploads': UPLOAD,
      'PUT /projects/p1/uploads/u1': { ...UPLOAD, received: 5 },
      'POST /projects/p1/files': ARM,
    });
    await click('Add a version');
    await pick(dialog().get('input[type="file"]'), file('arm final.stl'));
    // Another name is not another file.
    expect(fate('arm final.stl').element.value).toBe('arm');
    await submit('Stronger');
    await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(false), PATIENCE);
    expect(requests.find(({ route }) => route === 'POST /projects/p1/files')?.body).toEqual({
      upload_id: 'u1',
      name: 'arm final.stl',
      file_id: 'arm',
      comment: 'Stronger',
    });
  });

  const drop = async (...files: File[]) => {
    const [over, end] = ['dragover', 'drop'].map((name) =>
      Object.assign(new Event(name, { cancelable: true }), {
        dataTransfer: { types: ['Files'], files, dropEffect: '' },
      }),
    ) as unknown as [Event, Event];
    window.dispatchEvent(over);
    await flushPromises();
    const told = page.find('.drop p').exists() && page.text().includes('Drop the files to add them');
    window.dispatchEvent(end);
    await flushPromises();
    expect(end.defaultPrevented).toBe(true);
    return told;
  };
  /** What someone chose for a file. */
  const fate = (name: string) =>
    dialog().findAll('select')[listed().indexOf(name)] as DOMWrapper<HTMLSelectElement>;

  it('asks what each file becomes, and proposes the obvious', async () => {
    const { requests } = await openProject({
      'POST /projects/p1/uploads': UPLOAD,
      'PUT /projects/p1/uploads/u1': { ...UPLOAD, received: 5 },
      'POST /projects/p1/files': ARM,
    });
    await drop(file('arm_v10.stl'), file('arm_v9.stl'), file('elbow.stl'));
    // In the order of their numbers.
    expect(listed()).toEqual(['arm_v9.stl', 'arm_v10.stl', 'elbow.stl']);
    expect(['arm_v9.stl', 'arm_v10.stl', 'elbow.stl'].map((name) => fate(name).element.value)).toEqual(['arm', 'arm', '']);
    await fate('elbow.stl').setValue('arm');
    await fate('arm_v9.stl').setValue('');
    await submit();
    await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(false), PATIENCE);
    const sent = requests.filter(({ route }) => route === 'POST /projects/p1/files');
    expect(sent.map(({ body }) => (body as { file_id?: string }).file_id)).toEqual([undefined, 'arm', 'arm']);
  });

  it('says that another format cannot be a version', async () => {
    await openProject();
    await click('Add a version');
    await pick(dialog().get('input[type="file"]'), file('arm.step'));
    expect(dialog().text()).toContain('This is not the same format as arm.stl.');
    expect(fate('arm.step').element.value).toBe('');
  });

  const listed = () => dialog().findAll('li').map((one) => one.get('strong').text());

  it('takes files dropped anywhere, then on the window that sends them', async () => {
    await openProject();
    expect(await drop(file('hook.stl'))).toBe(true);
    expect(listed()).toEqual(['hook.stl']);
    await drop(file('base.stl'), file('hook.stl'));
    expect(listed()).toEqual(['base.stl', 'hook.stl']);
    await pick(dialog().get('input[type="file"]'), file('lid.stl'));
    await click('Take base.stl off the list', dialog());
    expect(listed()).toEqual(['hook.stl', 'lid.stl']);
  });

  it('takes a single file for a new version', async () => {
    await openProject();
    await click('Add a version');
    await drop(file('one.stl'), file('two.stl'));
    expect(listed()).toEqual(['one.stl']);
  });

  it('refuses the files of someone who can only look', async () => {
    await openProject({}, { role: 'viewer' });
    expect(page.find('.drop').exists()).toBe(false);
    window.dispatchEvent(
      Object.assign(new Event('drop', { cancelable: true }), { dataTransfer: { types: ['Files'], files: [file('a.stl')] } }),
    );
    await flushPromises();
    expect(page.find('[role="dialog"]').exists()).toBe(false);
  });

  describe('while they are on their way', () => {
    async function leave() {
      let arrive: (state: object) => void = () => undefined;
      const slow = new Promise<object>((resolve) => (arrive = resolve));
      const { requests } = await openProject({
        'POST /projects/p1/uploads': UPLOAD,
        'PUT /projects/p1/uploads/u1': () => slow,
        'POST /projects/p1/files': ARM,
        'DELETE /projects/p1/uploads/u1': undefined,
      });
      await drop(file('hook.stl'));
      await submit();
      await vi.waitFor(() => expect(requests.some(({ route }) => route.startsWith('PUT'))).toBe(true), PATIENCE);
      const windows = () => page.findAll('[role="dialog"]').map((one) => one.get('h2').text());
      // A finger that slips changes nothing, even once the window had time to answer.
      await page.get('.overlay').trigger('pointerdown', { pointerType: 'mouse' });
      await new Promise((resolve) => setTimeout(resolve, 40));
      expect(windows()).toEqual(['Add files']);
      await page.get('[role="dialog"] [aria-label="Close"]').trigger('click');
      await flushPromises();
      expect(windows()).toEqual(['Add files', 'Stop sending these files?']);
      return { requests, windows, arrive: () => arrive({ ...UPLOAD, received: 5 }) };
    }

    /** Whether the browser would ask before it closes the page. */
    const asks = () => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }));

    it('has the browser ask before the page is closed', async () => {
      expect(asks()).toBe(false);
      const { windows, arrive } = await leave();
      expect(asks()).toBe(true);
      await click('Keep sending');
      arrive();
      await vi.waitFor(() => expect(windows()).toEqual([]), PATIENCE);
      expect(asks()).toBe(false);
    });

    it('lets the page be closed once they were stopped', async () => {
      const { arrive } = await leave();
      await click('Stop sending');
      arrive();
      await vi.waitFor(() => expect(asks()).toBe(false), PATIENCE);
    });

    it('asks before it stops them', async () => {
      const { windows, arrive, requests } = await leave();
      await click('Keep sending');
      expect(windows()).toEqual(['Add files']);
      arrive();
      await vi.waitFor(() => expect(windows()).toEqual([]), PATIENCE);
      expect(requests.at(-1)?.route).not.toMatch(/^DELETE/);
      expect(requests.some(({ route }) => route === 'POST /projects/p1/files')).toBe(true);
    });

    it('stops them after a yes', async () => {
      const { windows, arrive, requests } = await leave();
      await click('Stop sending');
      expect(windows()).toEqual([]);
      arrive();
      await flushPromises();
      expect(requests.some(({ route }) => route === 'POST /projects/p1/files')).toBe(false);
    });

    it('takes the question away when they arrive first', async () => {
      const { windows, arrive } = await leave();
      arrive();
      await vi.waitFor(() => expect(windows()).toEqual([]), PATIENCE);
    });
  });

  describe('that are there already', () => {
    const PLACE = { project_id: 'p1', project: 'Desk lamp', file_id: 'arm', file: 'arm.stl', number: 2 };
    const start = async (more: Parameters<typeof openProject>[0] = {}) => {
      let begun = 0;
      const { requests } = await openProject({
        'POST /projects/p1/uploads': () => ({ ...UPLOAD, id: (begun += 1) === 1 ? 'u1' : 'u2' }),
        'PUT /projects/p1/uploads/u1': { ...UPLOAD, received: 5 },
        'PUT /projects/p1/uploads/u2': { ...UPLOAD, id: 'u2', received: 5 },
        'GET /projects/p1/uploads/u1/copy': PLACE,
        'GET /projects/p1/uploads/u2/copy': null,
        'DELETE /projects/p1/uploads/u1': undefined,
        'POST /projects/p1/files': ARM,
        ...more,
      });
      await drop(file('copy.stl'), file('new.stl'));
      await submit();
      await vi.waitFor(() => expect(dialog().get('button[type="submit"]').attributes('aria-busy')).not.toBe('true'), PATIENCE);
      const added = () =>
        requests.filter(({ route }) => route === 'POST /projects/p1/files').map(({ body }) => (body as { upload_id: string }).upload_id);
      const given = () => requests.filter(({ route }) => route.startsWith('DELETE')).map(({ route }) => route);
      return { added, given, begun: () => begun };
    };

    it('wait for a yes, while the others are added', async () => {
      const { added, given, begun } = await start();
      expect(listed()).toEqual(['copy.stl']);
      expect(dialog().get('[role="status"]').text()).toBe('You already have it: Desk lamp, arm.stl, v2');
      expect(added()).toEqual(['u2']);
      // It arrived already: it is not sent a second time.
      await click('Add anyway', dialog());
      await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(false), PATIENCE);
      expect([added(), given(), begun()]).toEqual([['u2', 'u1'], [], 2]);
    });

    it('are told again when others are sent after them', async () => {
      const { added } = await start();
      await drop(file('new.stl'));
      expect(dialog().get('button[type="submit"]').text()).toBe('Send');
      await submit();
      await vi.waitFor(() => expect(listed()).toEqual(['copy.stl']), PATIENCE);
      expect(added()).toEqual(['u2', 'u2']);
    });

    it('are given up when they are taken off the list, or when the window closes', async () => {
      const { added, given } = await start();
      await click('Take copy.stl off the list', dialog());
      expect([listed(), given()]).toEqual([[], ['DELETE /projects/p1/uploads/u1']]);
      expect(added()).toEqual(['u2']);
    });

    it('lead to the one that is there', async () => {
      const { given } = await start();
      const link = dialog().get('[role="status"] a');
      expect(link.attributes('href')).toBe('/projects/p1?file=arm');
      await link.trigger('click');
      await flushPromises();
      expect(page.find('[role="dialog"]').exists()).toBe(false);
      expect(given()).toEqual(['DELETE /projects/p1/uploads/u1']);
    });

    it('do not keep a file out when nobody can say it', async () => {
      const { added } = await start({ 'GET /projects/p1/uploads/u2/copy': fail(503, 'library_unavailable') });
      expect(added()).toEqual(['u2']);
    });
  });

  it('keeps only what did not arrive after a failure', async () => {
    let sent = 0;
    await openProject({
      'POST /projects/p1/uploads': UPLOAD,
      'PUT /projects/p1/uploads/u1': { ...UPLOAD, received: 5 },
      'POST /projects/p1/files': () => ((sent += 1) === 1 ? ARM : fail(422, 'wrong_content')),
    });
    await drop(file('ARM.stl'), file('new.stl'));
    // Two files cannot have the same name: there is no choice of a new one.
    expect(fate('ARM.stl').findAll('option').map((one) => one.text())).toEqual(['New version of arm.stl']);
    expect(fate('new.stl').element.value).toBe('');
    await submit();
    await vi.waitFor(() => expect(dialog().find('[role="alert"]').exists()).toBe(true), PATIENCE);
    expect(dialog().text()).toContain('The content does not match the extension');
    expect(dialog().findAll('li').map((one) => one.get('strong').text())).toEqual(['new.stl']);
  });
});

describe('uploads', () => {
  const MB = 1024 * 1024;
  const start = { id: 'u1', size: 9 * MB, received: 0 };
  beforeEach(() => void vi.useFakeTimers({ toFake: ['setTimeout'] }));
  afterEach(() => void vi.useRealTimers());

  /** Let the waits go by at once. */
  async function hurry<T>(work: Promise<T>): Promise<T | unknown> {
    let over = false;
    const result = work.catch((cause: unknown) => cause).finally(() => (over = true));
    while (!over) {
      await vi.advanceTimersByTimeAsync(60_000);
      await new Promise<void>((resolve) => {
        const timer = setInterval(() => {
          clearInterval(timer);
          resolve();
        });
      });
    }
    return result;
  }

  it('cuts smaller pieces until a proxy lets them through', async () => {
    const offsets: number[] = [];
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const request = input as Request;
      if (request.method === 'POST') return Response.json(start);
      const size = (await request.arrayBuffer()).byteLength;
      if (size > 4 * MB) return new Response('<html>413</html>', { status: 413 });
      const offset = Number(new URL(request.url).searchParams.get('offset'));
      offsets.push(offset);
      return Response.json({ ...start, received: offset + size });
    });
    const progress = vi.fn();
    expect(await sendFile('p1', new Blob([new Uint8Array(9 * MB)]), progress)).toBe('u1');
    expect(offsets).toEqual([0, 4 * MB, 8 * MB]);
    expect(progress).toHaveBeenLastCalledWith(1);
  });

  it('goes on after a lost connection, and gives up in the end', async () => {
    let failures = 2;
    serve({
      'POST /projects/p1/uploads': start,
      'PUT /projects/p1/uploads/u1': () => {
        if (failures > 0) {
          failures -= 1;
          throw new TypeError('Failed to fetch');
        }
        return { ...start, received: 9 * MB };
      },
    });
    const content = new Blob([new Uint8Array(9 * MB)]);
    expect(await hurry(sendFile('p1', content))).toBe('u1');

    failures = Infinity;
    expect(await hurry(sendFile('p1', content))).toMatchObject({ code: 'network' });
  });

  it('tells the server when someone gives up', async () => {
    const controller = new AbortController();
    const requests = serve({
      'POST /projects/p1/uploads': start,
      'PUT /projects/p1/uploads/u1': () => {
        controller.abort();
        throw new TypeError('aborted');
      },
      'DELETE /projects/p1/uploads/u1': undefined,
    });
    const sending = sendFile('p1', new Blob([new Uint8Array(9)]), undefined, controller.signal);
    await expect(sending).rejects.toBeInstanceOf(ApiFailure);
    expect(requests.at(-1)?.route).toBe('DELETE /projects/p1/uploads/u1');
  });
});

describe('photos', () => {
  /** A browser that can draw, which the pretend one cannot. */
  function drawing(width: number, height: number) {
    const picture = { width, height, close: vi.fn() };
    vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue(picture));
    const context = { fillRect: vi.fn(), drawImage: vi.fn(), fillStyle: '' };
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(context as never);
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((done) =>
      done(new Blob(['drawn'], { type: 'image/jpeg' })),
    );
    return context;
  }

  it('are drawn again before they leave the browser', async () => {
    const context = drawing(5120, 2560);
    const drawn = await redraw(new Blob(['with a position']));
    expect(await drawn.text()).toBe('drawn');
    expect(context.drawImage).toHaveBeenCalledWith(expect.anything(), 0, 0, 2560, 1280);
    vi.stubGlobal('createImageBitmap', vi.fn().mockRejectedValue(new Error('unknown')));
    await expect(redraw(new Blob(['?']))).rejects.toMatchObject({ code: 'unreadable_photo' });
  });

  it('are added, described and deleted', async () => {
    drawing(800, 600);
    const { wrapper, requests } = await openProject({
      'POST /projects/p1/uploads': { id: 'u1', size: 5, received: 0 },
      'PUT /projects/p1/uploads/u1': { id: 'u1', size: 5, received: 5 },
      'POST /projects/p1/photos': PROJECT.photos[0],
      'PATCH /projects/p1/photos/ph1': PROJECT.photos[0],
      'DELETE /projects/p1/photos/ph1': undefined,
    });
    await pick(wrapper.get('input[accept="image/*"]'), file('IMG_2026.jpg'));
    const added = () => requests.find(({ route }) => route === 'POST /projects/p1/photos')?.body;
    await vi.waitFor(() => expect(added()).toEqual({ upload_id: 'u1', caption: '' }), PATIENCE);
    await flushPromises();
    const photo = () => wrapper.get('img[alt="Front"]').trigger('click');
    await photo();
    await submit('Back');
    expect(requests.at(-2)?.body).toEqual({ caption: 'Back', framing: 50 });
    await photo();
    // Small pictures have its shape: they show all of it.
    expect(dialog().find('[role="slider"]').exists()).toBe(false);
    expect(dialog().text()).not.toContain('Centre');
    await agree(requests, () => click('Delete the photo', dialog()), 'It goes to the trash.', 'Delete the photo');
    expect(requests.at(-2)?.route).toBe('DELETE /projects/p1/photos/ph1');
  });
});

describe('the frame of a photo', () => {
  const PHOTO = { id: 'ph1', caption: 'Front', framing: 50, print_id: null };

  /** A photo open in its window, drawn 300 pixels large as its shape allows. */
  async function framed(width: number, height: number, routes = {}) {
    const shown = { ...PHOTO, width, height };
    vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(width);
    vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(height);
    Element.prototype.setPointerCapture = vi.fn();
    const { wrapper, requests } = await openProject({
      'GET /projects/p1': { ...PROJECT, photos: [shown] },
      'PATCH /projects/p1/photos/ph1': shown,
      ...routes,
    });
    await wrapper.get('img[alt="Front"]').trigger('click');
    const frame = dialog().get('[role="slider"]');
    const style = () => (frame.element as HTMLElement).style;
    const value = () => Number(frame.attributes('aria-valuenow'));
    const drag = async (from: object, to: object) => {
      await frame.trigger('pointerdown', { button: 0, pointerId: 1, ...from });
      await frame.trigger('pointermove', to);
      await frame.trigger('pointerup');
    };
    return { wrapper, requests, frame, style, value, drag };
  }

  it('slides along a photo that stands upright', async () => {
    const { wrapper, requests, frame, style, value, drag } = await framed(300, 400);
    // 225 of its 400 pixels are kept: 175 are left to slide on.
    expect(frame.attributes('aria-orientation')).toBe('vertical');
    expect([style().top, style().height]).toEqual(['21.875%', '56.25%']);
    await drag({ clientX: 0, clientY: 200 }, { clientX: 90, clientY: 165 });
    expect(value()).toBe(30);
    expect([style().top, style().height]).toEqual(['13.125%', '56.25%']);
    // Let go, it stays there. It never leaves the photo.
    await frame.trigger('pointermove', { clientY: 0 });
    expect(value()).toBe(30);
    await drag({ clientY: 200 }, { clientY: -900 });
    expect([value(), style().top]).toEqual([0, '0%']);
    // Another button of the mouse is not a hand.
    await drag({ clientY: 200, button: 2 }, { clientY: 300 });
    expect(value()).toBe(0);

    await dialog().get('form').trigger('submit');
    await flushPromises();
    expect(requests.at(-2)?.body).toEqual({ caption: 'Front', framing: 0 });
    expect(wrapper.find('[role="slider"]').exists()).toBe(false);
  });

  it('slides sideways on a wide one, with the keyboard too, and goes back to the middle', async () => {
    const { frame, style, value, drag } = await framed(800, 300);
    expect(frame.attributes('aria-orientation')).toBe('horizontal');
    expect([style().left, style().width]).toEqual(['25%', '50%']);
    await drag({ clientX: 100, clientY: 0 }, { clientX: 300, clientY: 80 });
    expect(value()).toBe(100);
    for (const [key, there] of [['ArrowLeft', 98], ['ArrowUp', 96], ['ArrowRight', 98], ['ArrowDown', 100], ['ArrowDown', 100], ['Home', 0], ['End', 100], ['a', 100]] as const) {
      await frame.trigger('keydown', { key });
      expect([key, value()]).toEqual([key, there]);
    }
    await click('Centre', dialog());
    expect(value()).toBe(50);
  });

  it('shows in the lists of the page', async () => {
    const { wrapper } = await openProject({ 'GET /projects/p1': { ...PROJECT, photos: [{ ...PHOTO, width: 3, height: 4, framing: 15 }] } });
    expect(wrapper.get('img[alt="Front"]').attributes('style')).toContain('object-position: 15% 15%');
  });
});

describe('notes', () => {
  it('come back after the window was closed by mistake', async () => {
    const { requests } = await openProject({
      'POST /projects/p1/notes': NOTE,
      'PUT /projects/p1/notes/n1': fail(409, 'changed_meanwhile'),
      'DELETE /projects/p1/notes/n1': undefined,
    });
    await click('New note');
    await dialog().get('textarea').setValue('# Settings');
    await click('Preview', dialog());
    await vi.waitFor(() => expect(dialog().get('h4').text()).toBe('Settings'), PATIENCE);
    await click('Close', dialog());
    await click('New note');
    expect(dialog().get('textarea').element.value).toBe('# Settings');
    await submit('Print');
    expect(requests.at(-2)?.body).toEqual({ title: 'Print', content: '# Settings' });

    await choose('Actions on the note Assembly', 'Change');
    await submit('Assembly', 'Screw it');
    expect(requests.at(-1)?.body).toMatchObject({ content: 'Screw it', revision: 3 });
    expect(dialog().text()).toContain('Someone changed this note in the meantime.');
    await click('Close', dialog());

    await choose('Actions on the note Assembly', 'Delete');
    await click('Delete', dialog());
    expect(requests.at(-2)?.route).toBe('DELETE /projects/p1/notes/n1');
  });

  it('show what they are now, when nothing was typed', async () => {
    let note = NOTE;
    const { wrapper } = await openProject({ 'GET /projects/p1': () => ({ ...PROJECT, notes: [note] }) });
    await choose('Actions on the note Assembly', 'Change');
    await click('Close', dialog());
    // Someone else changes it meanwhile.
    note = { ...NOTE, content: 'Screw it', revision: 4 };
    wrapper.getComponent(NotesSection).vm.$emit('changed');
    await flushPromises();
    await choose('Actions on the note Assembly', 'Change');
    expect(dialog().get('textarea').element.value).toBe('Screw it');
  });

  describe('that were changed', () => {
    const OLD = [
      { id: 'o2', title: 'Assembly', content: 'Screw it', written_at: '2026-12-20T18:00:00Z' },
      { id: 'o1', title: 'Gluing', content: '', written_at: '2026-12-19T18:00:00Z' },
    ];
    const HISTORY = '/projects/p1/notes/n1/history';
    const look = async (routes = {}, more: Partial<Project> = {}) => {
      const { requests } = await openProject({ [`GET ${HISTORY}`]: OLD, ...routes }, { notes: [{ ...NOTE, older: 2 }], ...more });
      await choose('Actions on the note Assembly', 'Old versions');
      return requests;
    };

    it('show what they said, the last change first', async () => {
      await look();
      const said = () => dialog().get('article').text();
      const versions = dialog().findAll('li button');
      expect(versions.map((one) => one.text().includes('Gluing'))).toEqual([false, true]);
      await vi.waitFor(() => expect(said()).toBe('Screw it'), PATIENCE);
      await versions[1]?.trigger('click');
      expect(said()).toBe('This version was empty.');
      expect(versions.map((one) => one.attributes('aria-current'))).toEqual([undefined, 'true']);
    });

    it('go back to one of them', async () => {
      const requests = await look({ [`POST ${HISTORY}/o1/restore`]: NOTE });
      await dialog().findAll('li button')[1]?.trigger('click');
      await click('Restore this version', dialog());
      expect(requests.at(-2)?.route).toBe(`POST ${HISTORY}/o1/restore`);
      expect(requests.at(-1)?.route).toBe('GET /projects/p1');
      expect(page.find('[role="dialog"]').exists()).toBe(false);
    });

    it('forget them after a question', async () => {
      const requests = await look({ [`DELETE ${HISTORY}`]: undefined });
      await agree(requests, () => click('Empty the history', dialog()), 'Empty the history of Assembly?', 'Empty the history');
      expect(requests.at(-2)?.route).toBe(`DELETE ${HISTORY}`);
      expect(page.find('[role="dialog"]').exists()).toBe(false);
    });

    it('say it when nothing comes', async () => {
      await look({ [`GET ${HISTORY}`]: fail(503, 'library_unavailable') });
      expect(dialog().find('ul').exists()).toBe(false);
      expect(dialog().text()).toContain('library');
    });

    it('are not proposed when they never changed', async () => {
      await openProject();
      await expect(choose('Actions on the note Assembly', 'Old versions')).rejects.toThrow('no button');
    });
  });

  it('cannot run anything, nor load a picture from elsewhere', () => {
    const place = document.createElement('div');
    place.append(
      render(
        [
          '# Title <img src=x onerror=alert(1)>',
          '[bad](javascript:alert(1)) [good](https://example.com)',
          '![spy](https://example.com/a.png)',
        ].join('\n\n'),
      ),
    );
    expect(place.querySelector('img, script, h1')).toBeNull();
    expect(place.querySelector('h4')?.textContent).toContain('Title <img');
    const links = [...place.querySelectorAll('a')];
    expect(links.map((link) => link.getAttribute('href'))).toEqual([
      'https://example.com',
      'https://example.com/a.png',
    ]);
    for (const link of links) {
      expect(link.rel).toBe('noopener noreferrer');
      expect(link.target).toBe('_blank');
    }
  });
});

describe('links', () => {
  it('are added, corrected and deleted', async () => {
    const { requests } = await openProject({
      'POST /projects/p1/links': PROJECT.links[0],
      'PUT /projects/p1/links/l1': PROJECT.links[0],
      'DELETE /projects/p1/links/l1': undefined,
    });
    await click('New link');
    await submit('https://example.com', 'Model');
    expect(requests.at(-2)?.body).toEqual({ title: 'Model', url: 'https://example.com' });
    await click('Change: Screw');
    await submit('https://example.com/screw', 'Long screw');
    expect(requests.at(-2)?.route).toBe('PUT /projects/p1/links/l1');
    await click('Change: Screw');
    await agree(requests, () => click('Delete', dialog()), 'Delete the link Screw?', 'Delete');
    expect(requests.at(-2)?.route).toBe('DELETE /projects/p1/links/l1');
  });
});

describe('people', () => {
  it('are let in and taken out by an owner', async () => {
    let known = false;
    const { requests } = await openProject({
      'PUT /projects/p1/members': () => (known ? PROJECT : fail(404, 'unknown_account')),
      'DELETE /projects/p1/members/bob-id': undefined,
    });
    await choose('Project actions', 'People');
    await submit('alice');
    expect(dialog().text()).toContain('No account has this username.');
    known = true;
    await submit('alice');
    expect(dialog().get('input').element.value).toBe('');
    await dialog().findAll('li select')[1]?.setValue('editor');
    await flushPromises();
    expect(requests.at(-1)?.body).toEqual({ username: 'bob', role: 'editor' });
    await agree(requests, () => click('Remove bob', dialog()), 'Remove bob from the project?', 'Remove');
    expect(requests.at(-2)?.route).toBe('DELETE /projects/p1/members/bob-id');
  });

  it('keep a role that the server refuses to change', async () => {
    await openProject({ 'PUT /projects/p1/members': fail(409, 'last_owner') });
    await choose('Project actions', 'People');
    const list = dialog().findAll<HTMLSelectElement>('li select')[0];
    await list?.setValue('viewer');
    await flushPromises();
    expect(dialog().text()).toContain('This is the only owner of the project.');
    expect(list?.element.value).toBe('owner');
  });

  it('are asked before they give up a role that they could not take back', async () => {
    const { requests } = await openProject(
      { 'PUT /projects/p1/members': PROJECT },
      {},
      { id: 'owner-id', username: 'owner', role: 'member' },
    );
    await choose('Project actions', 'People');
    const list = dialog().findAll<HTMLSelectElement>('li select')[0];
    const step = async () => {
      expect(list?.element.value).toBe('owner');
      await list?.setValue('viewer');
    };
    await agree(requests, step, 'Only another owner can give you this role back.', 'Give up this role');
    expect(requests.at(-1)?.body).toEqual({ username: 'owner', role: 'viewer' });
  });

  it('are told what an administrator keeps by leaving', async () => {
    const { requests } = await openProject({ 'DELETE /projects/p1/members/owner-id': undefined });
    await choose('Project actions', 'People');
    await agree(requests, () => click('Remove owner', dialog()), 'you will still see it', 'Leave');
    expect(requests.at(-2)?.route).toBe('DELETE /projects/p1/members/owner-id');
  });

  it('can leave by themselves', async () => {
    const { requests } = await openProject(
      { 'DELETE /projects/p1/members/bob-id': undefined, 'GET /projects': [] },
      { role: 'viewer' },
      { id: 'bob-id', username: 'bob', role: 'member' },
    );
    const replace = vi.spyOn(router, 'replace');
    await choose('Project actions', 'People');
    await agree(requests, () => click('Remove bob', dialog()), 'Leave the project?', 'Leave');
    expect(replace).toHaveBeenCalledWith('/projects');
  });
});

describe('trash', () => {
  const item = (id: string, more = {}) => ({
    id,
    kind: 'file',
    title: `${id}.stl`,
    project: 'Lamp',
    size: 1_200_000,
    deleted_at: '2026-12-21T12:00:00Z',
    deleted_by: 'owner',
    erased_at: '2027-01-20T12:00:00Z',
    printed_at: null,
    ...more,
  });

  it('names a print after its date', async () => {
    const printed = { kind: 'print', printed_at: '2026-12-20T12:00:00Z', size: 0 };
    serve({ 'GET /trash': [item('a', { ...printed, title: 'arm.stl, v1' }), item('b', { ...printed, title: '' })] });
    const wrapper = await open(TrashView);
    expect(wrapper.findAll('li strong').map((one) => one.text())).toEqual(['arm.stl, v1, Dec 20, 2026', 'Dec 20, 2026']);
    await click('Erase: Dec 20, 2026');
    expect(dialog().get('h2').text()).toContain('Dec 20, 2026');
  });

  it('gives things back', async () => {
    const lamp = item('Lamp', { kind: 'project', title: 'Lamp', project: null, size: 0 });
    serve({
      'GET /trash': [item('arm'), lamp],
      'POST /trash/arm/restore': { project_id: 'p1' },
      'GET /projects/p1': PROJECT,
    });
    const push = vi.spyOn(router, 'push');
    const wrapper = await open(TrashView);
    const [file, project] = wrapper.findAll('li').map((row) => row.text());
    expect(file).toContain('File of Lamp, 1.2 MB');
    expect(file).toContain('Deleted on Dec 21, 2026, erased on Jan 20, 2027');
    expect(project).toContain('LampProjectDeleted');
    await click('Restore: arm.stl');
    expect(push).toHaveBeenCalledWith('/projects/p1');
  });

  it('erases one thing, or everything', async () => {
    let left = [item('arm'), item('foot')];
    const requests = serve({
      'GET /trash': () => left,
      'DELETE /trash/arm': () => void (left = left.slice(1)),
      'DELETE /trash': () => void (left = []),
    });
    await open(TrashView);
    await click('Erase: arm.stl');
    expect(dialog().text()).toContain('Erase arm.stl?');
    await click('Erase', dialog());
    expect(page.findAll('li')).toHaveLength(1);
    await click('Empty the trash');
    await click('Empty the trash', dialog());
    expect(requests.at(-2)?.route).toBe('DELETE /trash');
    expect(page.text()).toContain('The trash is empty');
  });
});
