import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { expect, vi } from 'vitest';
import type { Component } from 'vue';

import type { Account, Project, SessionState } from '@/api/client';
import { router } from '@/router';
import { useSession } from '@/stores/session';

type Answer = unknown | ((body: unknown) => unknown);

/** An error answer: `fail(403, 'wrong_password')`. */
export function fail(status: number, code: string): Response {
  return Response.json({ code, message: code, fields: [] }, { status });
}

/**
 * A pretend server. Routes are written "GET /users". A function receives the body of the request.
 * Returns the requests it got, so that a test can check what was sent.
 */
export function serve(routes: Record<string, Answer>) {
  const requests: { route: string; query: URLSearchParams; body: unknown; headers: Headers }[] = [];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, options) => {
    const request =
      input instanceof Request ? input : new Request(new URL(input, window.location.href), options);
    // As a browser does: nothing leaves once it was stopped.
    request.signal.throwIfAborted();
    const { pathname, searchParams: query } = new URL(request.url);
    const route = `${request.method} ${pathname.replace('/api/v1', '')}`;
    const text = await request.text();
    const json = request.headers.get('content-type')?.includes('json');
    const body: unknown = json ? JSON.parse(text) : undefined;
    requests.push({ route, query, body, headers: request.headers });
    if (!(route in routes)) throw new Error(`unexpected request: ${route}`);
    const answer = routes[route];
    // An answer may take its time.
    const result = await (typeof answer === 'function' ? (answer as (b: unknown) => unknown)(body) : answer);
    if (result instanceof Response) return result.clone();
    return result === undefined ? new Response(null, { status: 204 }) : Response.json(result);
  });
  return requests;
}

/** The addresses that the page goes to by itself, out of this pretend browser. */
export function followed(): string[] {
  const addresses: string[] = [];
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    addresses.push(this.href.replace(window.location.origin, ''));
  });
  return addresses;
}

/** What a project says of a complete object while nothing is sliced nor bought. */
export const EMPTY: Project['complete'] = { files: [], hardware: null, total: null, price: null, currency: null };

/** A model that nobody signed. */
export const NOBODY = { designer: '', license: '', origin: '' };

/** What a project takes on the disks, in bytes. */
export const TAKEN: Project['size'] = {
  total: 0, files: 0, documents: 0, other_versions: 0, photos: 0, notes: 0, pictures: 0,
};

export const OWNER: Account = {
  id: 'owner-id',
  username: 'owner',
  role: 'admin',
  active: true,
  two_step: false,
  recovery_codes_left: 0,
  created_at: '2026-12-21T18:00:00Z',
};

export const signedIn = (account: Partial<Account> = {}) => ({
  state: 'signed_in' as const,
  account: { ...OWNER, ...account },
  csrf_token: 'proof',
});

/** Mount a page as a signed-in person sees it. */
export async function open(
  page: Component,
  account: Partial<Account> = {},
  journal: SessionState['journal'] = 'off',
) {
  const pinia = createPinia();
  setActivePinia(pinia);
  useSession().apply({ ...signedIn(account), journal });
  const wrapper = mount(page, { global: { plugins: [pinia, router] }, attachTo: document.body });
  await flushPromises();
  return wrapper;
}

/**
 * Something that takes away asks first. Checks that nothing left before the answer, that "Cancel"
 * sends nothing either, then says yes.
 */
export async function agree(
  requests: { route: string }[],
  ask: () => Promise<unknown>,
  says: string,
  button: string,
): Promise<void> {
  const windows = () => new DOMWrapper(document.body).findAll('[role="dialog"]');
  const press = async (name: string) => {
    await windows().at(-1)?.findAll('button').find((one) => one.text() === name)?.trigger('click');
    await flushPromises();
  };
  const sent = requests.length;
  for (const answer of ['Cancel', button]) {
    await ask();
    expect(windows().at(-1)?.text()).toContain(says);
    expect(requests).toHaveLength(sent);
    await press(answer);
  }
  expect(requests.length).toBeGreaterThan(sent);
}
