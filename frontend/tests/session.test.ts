import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { api, ApiFailure, connection, unwrap } from '@/api/client';
import App from '@/App.vue';
import { connection as howItCame, copyField, takeSecret } from '@/browser';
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
    serve({ 'GET /session': signedIn(), 'GET /projects': [], 'GET /recent-files': [] });
    const wrapper = await start('/');
    expect(wrapper.get('nav').text()).toContain('Settings');
    useSession().forget();
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/sign-in'));
    await flushPromises();
    expect(wrapper.find('nav').exists()).toBe(false);
  });

  it('signs out from any page', async () => {
    const requests = serve({ 'GET /session': signedIn(), 'DELETE /session': undefined });
    const wrapper = await start('/');
    const [leave] = wrapper.findAll('header button').filter((one) => one.text() === 'Sign out');
    await leave?.trigger('click');
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/sign-in'));
    expect(requests.at(-1)?.route).toBe('DELETE /session');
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

  it('takes the secret out of the address bar', () => {
    window.history.replaceState(null, '', '/join#s3cret');
    expect(takeSecret()).toBe('s3cret');
    expect(window.location.href).not.toContain('s3cret');
    expect(takeSecret()).toBe('');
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
