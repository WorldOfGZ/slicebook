import { createPinia, setActivePinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { api, unwrap } from '@/api/client';
import { askWhetherLate, hear, isAsking, isLate, watchParts } from '@/fresh';
import { heading, router } from '@/router';
import { useSession } from '@/stores/session';

import { serve, signedIn } from './server';

/** An answer of a server that has this build of the page. */
const from = (build?: string) => new Response(null, { headers: build ? { 'X-Slicebook-Build': build } : {} });
const assign = vi.fn();

beforeEach(() => {
  const script = document.createElement('script');
  script.type = 'module';
  script.setAttribute('src', '/assets/index-one.js');
  document.body.append(script);
  const { href, origin, pathname, search, hash, host, protocol } = window.location;
  vi.stubGlobal('location', { href, origin, pathname, search, hash, host, protocol, assign });
});
afterEach(() => {
  hear(from('index-one.js'));
  vi.unstubAllGlobals();
  assign.mockReset();
});

describe('a page that is open during an update', () => {
  it('knows that it is the old one', async () => {
    serve({ 'GET /session': () => new Response(JSON.stringify(signedIn()), { headers: { 'Content-Type': 'application/json', 'X-Slicebook-Build': 'index-two.js' } }) });
    hear(from('index-one.js'));
    expect(isLate()).toBe(false);
    await unwrap(api.GET('/api/v1/session'));
    expect(isLate()).toBe(true);
    // What is in front of the server says nothing of it.
    hear(from());
    expect(isLate()).toBe(true);
    // Back to the version before.
    hear(from('index-one.js'));
    expect(isLate()).toBe(false);
  });

  it('does not take the interface in development for an old one', () => {
    document.querySelector('script')?.setAttribute('src', '/src/main.ts');
    hear(from('index-two.js'));
    expect(isLate()).toBe(false);
  });

  it('loads the next page whole, and keeps the one on screen', async () => {
    setActivePinia(createPinia());
    useSession().apply(signedIn());
    await router.push('/');
    hear(from('index-two.js'));
    // The same page, with something else on it.
    await router.push('/?hint=1');
    expect(assign).not.toHaveBeenCalled();
    void router.push('/projects?tag=lamp');
    await vi.waitFor(() => expect(assign).toHaveBeenCalledWith('/projects?tag=lamp'));
    expect(router.currentRoute.value.path).toBe('/');
    expect(heading).toBe('/projects?tag=lamp');
  });

  it('asks the server when a part of it is missing', async () => {
    const answer = vi.spyOn(globalThis, 'fetch').mockResolvedValue(from('index-one.js'));
    const told = vi.fn();
    watchParts('/api/v1/health', () => '/prints', told);
    const miss = async (asked: number) => {
      const payload = new Error('Unable to preload CSS');
      window.dispatchEvent(Object.assign(new Event('vite:preloadError'), { payload }));
      // Until the server answers, it is not a problem to write down.
      expect(isAsking(payload)).toBe(true);
      await vi.waitFor(() => expect(answer).toHaveBeenCalledTimes(asked));
      await new Promise((done) => setTimeout(done));
      return payload;
    };
    // The same build: loading it again would change nothing.
    const missing = await miss(1);
    expect(assign).not.toHaveBeenCalled();
    expect(told).toHaveBeenLastCalledWith(missing);
    expect(isAsking(missing)).toBe(false);
    // The server is starting again: a page is better than the one of the browser.
    answer.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    await miss(2);
    expect(assign).not.toHaveBeenCalled();
    answer.mockResolvedValue(from('index-two.js'));
    const updated = await miss(3);
    expect(assign).toHaveBeenCalledExactlyOnceWith('/prints');
    expect(told).toHaveBeenCalledTimes(2);
    expect(isAsking(updated)).toBe(true);
    expect(await askWhetherLate('/api/v1/health')).toBe(true);
  });
});
