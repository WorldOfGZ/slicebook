import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createRouter, createWebHistory } from 'vue-router';

import { api, ApiFailure, connection, unwrap } from '@/api/client';
import App from '@/App.vue';
import { connection as howItCame, copyField, takeSecret, within } from '@/browser';
import { redirect, router } from '@/router';
import { useSession } from '@/stores/session';

import { fail, serve, signedIn } from './server';

beforeEach(() => {
  setActivePinia(createPinia());
  delete connection.csrfToken;
});

describe('API client', () => {
  it('proves every change, once signed in', async () => {
    const requests = serve({ 'GET /me': {}, 'GET /projects': [], 'GET /recent-files': [], 'DELETE /session': undefined });
    useSession().apply(signedIn());
    await unwrap(api.GET('/api/v1/me'));
    await unwrap(api.DELETE('/api/v1/session'));
    expect(requests.map(({ headers }) => headers.get('x-csrf-token'))).toEqual([null, 'proof']);
  });

  it('forgets the account when the server says the session ended', async () => {
    serve({ 'GET /me': fail(401, 'signed_out') });
    const session = useSession();
    session.apply(signedIn());
    await expect(unwrap(api.GET('/api/v1/me'))).rejects.toThrow(ApiFailure);
    expect(session.state).toBe('signed_out');
    expect(session.account).toBeUndefined();
  });

  it.each([
    ['sends elsewhere', () => Object.defineProperty(new Response(), 'type', { value: 'opaqueredirect' })],
    ['asks for a password', () => new Response('<html>', { status: 401 })],
  ])('knows when something in front of the server %s', async (_, answer) => {
    // What a browser gives for an answer that is not followed has no status either.
    const fetch = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => {
      const given = answer();
      return given.type === 'opaqueredirect' ? Object.defineProperty(given, 'ok', { value: false }) : given;
    });
    const session = useSession();
    session.apply(signedIn());
    await expect(unwrap(api.GET('/api/v1/me'))).rejects.toMatchObject({ code: 'front_sign_in' });
    expect(fetch.mock.calls[0]?.[1]).toMatchObject({ redirect: 'manual' });
    expect([session.state, session.front]).toEqual(['signed_in', true]);
    // Put off, it does not come back at each request, until it was solved once.
    session.postpone();
    await expect(unwrap(api.GET('/api/v1/me'))).rejects.toThrow(ApiFailure);
    expect(session.front).toBe(false);
    session.apply(signedIn());
    await expect(unwrap(api.GET('/api/v1/me'))).rejects.toThrow(ApiFailure);
    expect(session.front).toBe(true);
  });
});

describe('who sees which page', () => {
  const visit = async (path: string) => redirect(router.resolve(path) as never);

  it.each([
    ['setup', '/', '/setup'],
    ['setup', '/setup', true],
    ['setup', '/sign-in', '/setup'],
    ['signed_out', '/setup', { path: '/sign-in', query: { next: '/setup' } }],
    ['signed_out', '/', { path: '/sign-in', query: {} }],
    ['signed_out', '/settings/people', { path: '/sign-in', query: { next: '/settings/people' } }],
    ['signed_out', '/sign-in', true],
    ['signed_out', '/join', true],
    ['signed_out', '/no/such/page', true],
  ])('while %s, %s leads to %j', async (state, path, expected) => {
    serve({ 'GET /session': { state } });
    expect(await visit(path)).toEqual(expected);
  });

  it.each([
    ['admin', '/settings/people', true],
    ['member', '/settings/people', '/settings'],
    ['member', '/settings/tokens', true],
    ['member', '/sign-in', '/'],
  ] as const)('a signed-in %s who opens %s gets %j', async (role, path, expected) => {
    serve({ 'GET /session': signedIn({ role }) });
    expect(await visit(path)).toEqual(expected);
  });
});

describe('App', () => {
  const start = async (path: string) => {
    const pinia = createPinia();
    setActivePinia(pinia);
    await router.push({ path, force: true });
    const wrapper = mount(App, { global: { plugins: [pinia, router] } });
    await flushPromises();
    return wrapper;
  };

  it('explains a server that does not answer, then goes on', async () => {
    serve({ 'GET /session': fail(503, 'unavailable') });
    const wrapper = await start('/settings/tokens');
    expect(wrapper.text()).toContain('its database does not respond');
    serve({ 'GET /session': { state: 'signed_out' } });
    await wrapper.get('main button').trigger('click');
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/sign-in'));
    expect(router.currentRoute.value.query.next).toBe('/settings/tokens');
  });

  it('goes back to signing in when the session ends', async () => {
    serve({
      'GET /session': signedIn(), 'GET /projects': [], 'GET /recent-files': [], 'GET /waiting': [], 'HEAD /health': undefined,
    });
    const wrapper = await start('/');
    expect(wrapper.get('nav').text()).toContain('Settings');
    useSession().forget();
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/sign-in'));
    await flushPromises();
    expect(wrapper.find('nav').exists()).toBe(false);
  });

  it('offers to sign in again when the way to the server is closed', async () => {
    serve({
      'GET /session': signedIn(), 'GET /projects': [], 'GET /recent-files': [], 'GET /waiting': [], 'HEAD /health': undefined,
    });
    await start('/');
    const page = new DOMWrapper(document.body);
    const dialog = () => page.find('[role="dialog"]');
    const session = useSession();

    session.front = true;
    await flushPromises();
    // Nothing would be lost: this page is loaded again.
    expect(dialog().text()).toContain('Your access has ended');
    expect(dialog().find('a').exists()).toBe(false);
    const later = dialog().findAll('button').find((one) => one.text() === 'Later');
    await later?.trigger('click');
    await flushPromises();
    expect([session.front, dialog().exists()]).toEqual([false, false]);

    // Someone is typing in another window.
    const typing = document.createElement('div');
    typing.setAttribute('role', 'dialog');
    typing.append(document.createElement('form'));
    document.body.prepend(typing);
    session.front = true;
    await flushPromises();
    typing.remove();
    expect(dialog().text()).toContain('What you typed stays here');
    expect(dialog().get('a').attributes()).toMatchObject({ href: '/', target: '_blank' });
    // Back from the other tab.
    document.dispatchEvent(new Event('visibilitychange'));
    await vi.waitFor(() => expect(session.front).toBe(false));
    await flushPromises();
    expect(dialog().exists()).toBe(false);
  });

  it('signs out from any page', async () => {
    const requests = serve({
      'GET /session': signedIn(), 'DELETE /session': undefined, 'GET /projects': [], 'GET /recent-files': [], 'GET /waiting': [],
    });
    const wrapper = await start('/');
    const [leave] = wrapper.findAll('header button').filter((one) => one.text() === 'Sign out');
    await leave?.trigger('click');
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/sign-in'));
    // On a slow computer, a page of a test before may still ask whether the server is there.
    expect(requests.map(({ route }) => route)).toContain('DELETE /session');
  });

  describe('without "Stay signed in"', () => {
    const passing = { ...signedIn(), kept: false };
    const routes = { 'GET /session': passing, 'DELETE /session': undefined, 'GET /me': {}, 'GET /projects': [], 'GET /recent-files': [], 'GET /waiting': [] };
    const KEY = 'slicebook.open';
    const known = () => JSON.parse(localStorage.getItem(KEY) ?? '{}') as { pages?: Record<string, number>; left?: number };
    const where = () => router.currentRoute.value.path;
    const leave = () => window.dispatchEvent(new Event('pagehide'));

    it('signs out when Slicebook was closed since', async () => {
      const requests = serve(routes);
      await start('/');
      await vi.waitFor(() => expect(where()).toBe('/sign-in'));
      // As above, on a slow computer
      const sent = requests.find(({ route }) => route === 'DELETE /session');
      expect(sent?.headers.get('x-csrf-token')).toBe('proof');
      expect(useSession().state).toBe('signed_out');
    });

    it.each<[string, number, () => object]>([
      ['it is loaded again', 0, () => ({ left: Date.now() - 2000 })],
      ['it is open in another page', 1, () => ({ pages: { other: Date.now() - 600_000 } })],
    ])('goes on when %s', async (_, others, before) => {
      localStorage.setItem(KEY, JSON.stringify(before()));
      serve(routes);
      await start('/');
      expect(where()).toBe('/');
      // This page is open, then closed.
      expect(Object.keys(known().pages ?? {})).toHaveLength(others + 1);
      leave();
      expect(Object.keys(known().pages ?? {})).toHaveLength(others);
      expect(known().left).toBeGreaterThan(Date.now() - 1000);
    });

    it('does not count a page that crashed long ago', async () => {
      const yesterday = Date.now() - 86_400_000;
      localStorage.setItem(KEY, JSON.stringify({ pages: { crashed: yesterday }, left: yesterday }));
      serve(routes);
      await start('/');
      await vi.waitFor(() => expect(where()).toBe('/sign-in'));
    });

    it('tells the server that someone is there, until it is closed', async () => {
      vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] });
      try {
        const requests = serve(routes);
        const session = useSession();
        const beats = () => requests.filter(({ route }) => route === 'GET /me').length;
        session.apply(passing);
        vi.advanceTimersByTime(600_000);
        await vi.waitFor(() => expect(beats()).toBe(2));
        session.apply({ ...passing, kept: true });
        vi.advanceTimersByTime(600_000);
        await flushPromises();
        expect(beats()).toBe(2);
      } finally {
        vi.useRealTimers();
      }
    });

    it('leaves it to the server when nothing can be stored', async () => {
      vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
        throw new Error('blocked');
      });
      serve(routes);
      await start('/');
      expect(where()).toBe('/');
    });
  });

  it('asks for the password again, then does what was asked', async () => {
    let confirmed = false;
    const token = { id: 't1', name: 'Backup', scope: 'read', created_at: '2026-12-22T10:00:00Z', expires_at: null, last_used_at: null, project_id: null };
    const requests = serve({
      'GET /session': signedIn(),
      'GET /me/tokens': [],
      'GET /projects': [],
      'POST /me/tokens': () => (confirmed ? { token, secret: 'sb_x' } : fail(403, 'confirm_password')),
      'POST /me/confirm': ({ password }: { password: string }) => {
        confirmed = password === 'right';
        return confirmed ? undefined : fail(403, 'wrong_password');
      },
    });
    await start('/settings/tokens');
    const page = new DOMWrapper(document.body);
    const ask = async () => {
      const work = unwrapped();
      await vi.waitFor(() => expect(page.find('[role="dialog"]').exists()).toBe(true));
      return work;
    };
    const { useAction } = await import('@/api/action');
    const action = useAction();
    const unwrapped = () => {
      const done = action.run(() => unwrap(api.POST('/api/v1/me/tokens', { body: { name: 'Backup', scope: 'read', days: 1 } })));
      return { done };
    };
    const { done } = await ask();
    const type = async (password: string) => {
      await page.get('[role="dialog"] input[type="password"]').setValue(password);
      await page.get('[role="dialog"] form').trigger('submit');
      await flushPromises();
    };
    await type('wrong');
    expect(page.get('[role="dialog"] [role="alert"]').text()).toBe('This is not your current password.');
    await type('right');
    expect(await done).toBe(true);
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(requests.filter(({ route }) => route === 'POST /me/tokens')).toHaveLength(2);

    confirmed = false;
    const second = await ask();
    await page.get('[role="dialog"] [aria-label="Close"]').trigger('click');
    expect(await second.done).toBe(false);
    expect(action.error.value).toBe('confirm_password');
  });

  it('offers a way back on an unknown address', async () => {
    serve({ 'GET /session': { state: 'signed_out' } });
    const wrapper = await start('/nowhere/at/all');
    expect(wrapper.text()).toContain('Page not found');
    expect(wrapper.get('main a').attributes('href')).toBe('/');
  });
});

describe('browser', () => {
  it.each([
    ['http:', 'nas.local', 'clear'],
    ['http:', 'localhost', 'device'],
    ['https:', 'nas.local', 'encrypted'],
  ])('%s//%s: %s', (protocol, hostname, expected) => {
    expect(howItCame({ protocol, hostname })).toBe(expected);
  });

  it('takes the secret out of the address bar at once', () => {
    window.history.replaceState(null, '', '/join#s3cret');
    const replace = vi.fn(async () => undefined);
    expect(takeSecret({ replace })).toBe('s3cret');
    expect(window.location.href).not.toContain('s3cret');
    expect(takeSecret({ replace })).toBe('');
    expect(replace).toHaveBeenCalledExactlyOnceWith('/join');
  });

  it('takes the secret out of the history too', async () => {
    window.history.replaceState(null, '', '/join#s3cret');
    const pages = ['/join', '/sign-in'].map((path) => ({ path, component: { render: () => null } }));
    const own = createRouter({ history: createWebHistory(), routes: pages });
    await own.push('/join#s3cret');
    expect(takeSecret(own)).toBe('s3cret');
    await flushPromises();
    // The router writes the address of the page back into the history when one leaves it.
    const written = vi.spyOn(window.history, 'replaceState');
    await own.push('/sign-in');
    expect(JSON.stringify([written.mock.calls, window.history.state])).not.toContain('s3cret');
  });

  it.each([
    ['/projects?tag=lamp#top', '/projects?tag=lamp#top'],
    ['//example.com/a', '/'],
    ['/\\example.com/a', '/'],
    ['/a/..//example.com', '/'],
    ['/\t/example.com', '/'],
    ['https://example.com/', '/'],
    ['javascript:alert(1)', '/'],
    ['http://[', '/'],
  ])('goes on to %s only if it is here', (address, expected) => {
    expect(within(address)).toBe(expected);
  });

  it('copies a selection when the clipboard is not available', async () => {
    // Browsers only give the clipboard to pages served over HTTPS.
    const legacy = vi.fn(() => true);
    document.execCommand = legacy;
    const field = document.createElement('textarea');
    field.value = 'text';
    expect(await copyField(field)).toBe(true);
    expect(legacy).toHaveBeenCalledWith('copy');
  });

  it('copies with the clipboard when it can', async () => {
    const writeText = vi.fn(async () => undefined);
    vi.stubGlobal('navigator', { clipboard: { writeText } });
    const field = document.createElement('textarea');
    field.value = 'text';
    expect(await copyField(field)).toBe(true);
    expect(writeText).toHaveBeenCalledWith('text');
    vi.unstubAllGlobals();
  });
});
