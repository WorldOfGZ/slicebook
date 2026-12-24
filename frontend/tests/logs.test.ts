import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { type App, createApp, h } from 'vue';

import { useAction } from '@/api/action';
import { api, ApiFailure, connection, type LogEntry, unwrap } from '@/api/client';
import { watchParts } from '@/fresh';
import { forgetProblems, tell, watchProblems } from '@/problems';
import { useSession } from '@/stores/session';
import LogsPage from '@/views/settings/LogsPage.vue';

import { fail, open, serve } from './server';

const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');

async function click(text: string, where: Pick<DOMWrapper<Element>, 'findAll'> = page): Promise<void> {
  const button = where.findAll('button').find((one) => one.text() === text);
  if (!button) throw new Error(`no button "${text}"`);
  await button.trigger('click');
  await flushPromises();
}

const line = (id: number, more: Partial<LogEntry> = {}): LogEntry => ({
  id: String(id), at: '2026-12-23T08:00:00Z', level: 'info', source: 'core.http', event: 'started', details: {}, trace: null, ...more,
});
const REFUSED = line(3, {
  event: 'request',
  details: { method: 'POST', path: '/api/v1/session', status: '401', code: 'wrong_credentials' },
});
const BROKEN = line(2, {
  level: 'error', event: 'unhandled error', details: { error: 'KeyError' }, trace: 'KeyError\n  slicebook/api/v1/files.py:12 in send',
});
const SETTINGS = {
  trusted_proxies: [], audit_days: 90, trash_days: 30, print_journal: true, public_address: null, max_upload_mb: 500, check_updates: null, log_level: 'info',
};
const settings = { settings: SETTINGS, seen_address: null };

describe('logs', () => {
  it('say what happened, how serious it is, and where', async () => {
    serve({ 'GET /logs': [REFUSED, BROKEN, line(1, { level: 'warning' })], 'GET /settings': settings });
    const wrapper = await open(LogsPage);
    const [first, second, third] = wrapper.findAll('li');
    // A request is known by its address, which is not said twice.
    expect(first?.get('strong').text()).toBe('POST /api/v1/session');
    expect(first?.get('code').text()).toBe('status=401  code=wrong_credentials');
    expect(first?.find('details').exists()).toBe(false);
    expect(second?.text()).toContain('Error');
    expect(second?.get('pre').text()).toContain('slicebook/api/v1/files.py:12 in send');
    expect(third?.text()).toContain('Warning');
    expect(third?.find('code').exists()).toBe(false);
  });

  it('are filtered, and read again', async () => {
    const asked: (string | null)[] = [];
    serve({ 'GET /logs': [BROKEN], 'GET /settings': settings });
    const wrapper = await open(LogsPage);
    const fetched = vi.mocked(globalThis.fetch);
    fetched.mockImplementation(async (request) => {
      asked.push(new URL((request as Request).url).searchParams.get('level'));
      return Response.json([]);
    });
    await wrapper.get('.filter select').setValue('error');
    await flushPromises();
    expect(wrapper.text()).toContain('No problem to show.');
    await click('Refresh');
    await wrapper.get('.filter select').setValue('debug');
    await flushPromises();
    expect(wrapper.text()).toContain('No line to show.');
    expect(asked).toEqual(['error', 'error', 'debug']);
  });

  it('come by pages', async () => {
    const all = Array.from({ length: 70 }, (_, at) => line(100 - at));
    serve({ 'GET /settings': settings });
    vi.mocked(globalThis.fetch).mockImplementation(async (request) => {
      const { pathname, searchParams } = new URL((request as Request).url);
      if (pathname.endsWith('/settings')) return Response.json(settings);
      const before = Number(searchParams.get('before') ?? Infinity);
      return Response.json(all.filter(({ id }) => Number(id) < before).slice(0, 50));
    });
    const wrapper = await open(LogsPage);
    expect(wrapper.findAll('li')).toHaveLength(50);
    await click('Show older lines');
    expect(wrapper.findAll('li')).toHaveLength(70);
    expect(wrapper.text()).not.toContain('Show older lines');
  });

  it('say as much as one chooses, without touching the other settings', async () => {
    // Someone else changed another setting since the page was opened.
    let known: object = SETTINGS;
    const requests = serve({
      'GET /logs': [],
      'GET /settings': () => ({ ...settings, settings: known }),
      'PUT /settings': (body: unknown) => body,
    });
    const wrapper = await open(LogsPage);
    expect(wrapper.text()).toContain('Problems, what was changed and what was refused.');
    known = { ...SETTINGS, trash_days: 7 };
    await wrapper.get('.detail select').setValue('debug');
    await flushPromises();
    expect(requests.at(-1)?.body).toEqual({ ...SETTINGS, trash_days: 7, log_level: 'debug' });
    expect(wrapper.text()).toContain('Everything, down to each page that is read.');
  });

  it('are seen before they are shared', async () => {
    const text = 'Slicebook 0.2.0\n\n2026-12-23 08:00:00 INFO    main: started\n';
    serve({ 'GET /logs': [], 'GET /settings': settings, 'GET /logs/report': () => new Response(text) });
    const saved: Blob[] = [];
    URL.createObjectURL = vi.fn((blob: Blob) => {
      saved.push(blob);
      return 'blob:report';
    });
    URL.revokeObjectURL = vi.fn();
    const names: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      names.push(this.download);
    });
    await open(LogsPage);
    useSession().version = { installed: '0.2.0', available: null, asked: true, read: null };
    await click('Export');
    expect(dialog().get('textarea').element.value).toBe(text);
    const link = dialog().get('a');
    expect(link.attributes('href')).toMatch(/\/issues\/new\?template=bug\.yml&version=0\.2\.0$/);
    // GitHub does not learn where Slicebook is.
    expect(link.attributes('rel')).toContain('noreferrer');
    await click('Download', dialog());
    expect(names[0]).toMatch(/^slicebook-logs-\d{4}-\d\d-\d\d\.txt$/);
    expect(await saved[0]?.text()).toBe(text);
  });

  it('are emptied once someone is sure', async () => {
    let lines = [BROKEN];
    const requests = serve({
      'GET /logs': () => lines,
      'GET /settings': settings,
      'DELETE /logs': fail(503, 'library_unavailable'),
    });
    const wrapper = await open(LogsPage);
    const ask = async () => {
      await wrapper.get('button[aria-label="Actions on the logs"]').trigger('click');
      await flushPromises();
      await click('Empty the logs');
    };
    await ask();
    expect(requests.some(({ route }) => route === 'DELETE /logs')).toBe(false);
    await click('Empty the logs', dialog());
    expect(dialog().text()).toContain('cannot reach the library');
    serve({ 'GET /logs': () => lines, 'DELETE /logs': () => void (lines = []) });
    await click('Empty the logs', dialog());
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(wrapper.text()).toContain('No line to show.');
  });

  it('say why they cannot be read', async () => {
    serve({ 'GET /logs': fail(500, 'internal'), 'GET /settings': fail(500, 'internal'), 'GET /logs/report': fail(500, 'internal') });
    const wrapper = await open(LogsPage);
    const said = () => wrapper.text().split('Something went wrong on the server.').length - 1;
    expect(said()).toBe(1);
    await click('Export');
    expect(said()).toBe(2);
    expect(page.find('[role="dialog"]').exists()).toBe(false);
  });
});

describe('problems of the interface', () => {
  const told = () => serve({ 'POST /logs': undefined });

  beforeEach(() => {
    forgetProblems();
    connection.csrfToken = 'proof';
    connection.onProblem = undefined;
  });

  it('are told once, with the kind of page and not which one', async () => {
    const requests = told();
    watchProblems({ config: {} } as App, () => '/projects/:id');
    const problem = new TypeError("Cannot read properties of undefined (reading 'x')");
    tell(problem);
    tell(problem);
    await flushPromises();
    expect(requests).toHaveLength(1);
    expect(requests[0]?.body).toEqual({
      level: 'error', name: 'TypeError', reason: problem.message, stack: problem.stack, page: '/projects/:id',
    });
  });

  it('stay here when the server knows them, or when nobody is signed in', async () => {
    const requests = told();
    tell(new ApiFailure('not_found', 'gone'));
    tell(new DOMException('stopped', 'AbortError'));
    connection.csrfToken = undefined;
    tell(new Error('from a stranger'));
    await flushPromises();
    expect(requests).toEqual([]);
  });

  it('have a name that the server takes, and an end', async () => {
    const requests = told();
    tell('only words', 'warning');
    const odd = new Error('odd');
    odd.name = 'not a name';
    tell(odd);
    for (let at = 0; at < 50; at += 1) tell(new Error(`again ${at}`));
    await flushPromises();
    expect(requests[0]?.body).toMatchObject({ level: 'warning', name: 'Error', reason: 'only words' });
    expect(requests[1]?.body).toMatchObject({ name: 'Error', reason: 'odd' });
    expect(requests).toHaveLength(20);
  });

  it('do not make another one when the server is away', async () => {
    const requests = serve({});
    tell(new Error('lost'));
    // An error here would be one more that nobody caught, and fail the test.
    await flushPromises();
    expect(requests).toHaveLength(1);
  });

  it('are found wherever they happen', async () => {
    const requests = told();
    const app = createApp(() => h('button', { onClick: () => { throw new RangeError('in a component'); } }));
    // The pretend browser does not have it.
    globalThis.reportError = (error: unknown) => void window.dispatchEvent(new ErrorEvent('error', { error }));
    watchProblems(app, () => '/');
    const place = document.createElement('div');
    app.mount(place);
    place.querySelector('button')?.click();
    window.dispatchEvent(Object.assign(new Event('unhandledrejection'), { reason: new Error('a promise') }));
    // Remarks of the browser come without an error.
    window.dispatchEvent(new ErrorEvent('error', { message: 'ResizeObserver loop' }));
    await useAction().run(async () => {
      throw new SyntaxError('in an action');
    });
    await flushPromises();
    app.unmount();
    expect(requests.map(({ body }) => (body as { name: string }).name)).toEqual(['RangeError', 'Error', 'SyntaxError']);
  });

  it('wait for the server when a part of the page is missing', async () => {
    const health = Promise.withResolvers<Response>();
    const requests = serve({ 'POST /logs': undefined, 'HEAD /health': () => health.promise });
    const reported = vi.fn();
    globalThis.reportError = reported;
    watchParts('/api/v1/health', () => '/', tell);
    const payload = new Error('Unable to preload CSS');
    window.dispatchEvent(Object.assign(new Event('vite:preloadError'), { payload }));
    // Whoever wanted it fails too.
    const app = createApp(() => h('button', { onClick: () => { throw payload; } }));
    watchProblems(app, () => '/');
    const place = document.createElement('div');
    app.mount(place);
    place.querySelector('button')?.click();
    const refused = Object.assign(new Event('unhandledrejection', { cancelable: true }), { reason: payload });
    window.dispatchEvent(refused);
    await flushPromises();
    expect(refused.defaultPrevented).toBe(true);
    expect(requests.map(({ route }) => route)).toEqual(['HEAD /health']);
    expect(reported).not.toHaveBeenCalled();
    // No update: a part should not be missing.
    health.resolve(new Response());
    await vi.waitFor(() => expect(requests).toHaveLength(2));
    expect(requests[1]).toMatchObject({ route: 'POST /logs', body: { reason: payload.message } });
    app.unmount();
  });

  it('include an answer that is not from Slicebook, and not a sign-in in front of it', async () => {
    const problems: unknown[][] = [];
    connection.onProblem = (...problem) => problems.push(problem);
    const answers = [
      new Response('<h1>Too large</h1>', { status: 413 }),
      new Response('<h1>Sign in</h1>', { status: 401 }),
      Response.json({ code: 'not_found', message: '', fields: [] }, { status: 404 }),
    ];
    for (const answer of answers) {
      serve({ 'GET /me': answer });
      await expect(unwrap(api.GET('/api/v1/me'))).rejects.toThrow(ApiFailure);
    }
    expect(problems).toEqual([[new Error('answer 413 that is not from Slicebook'), 'warning']]);
  });
});
