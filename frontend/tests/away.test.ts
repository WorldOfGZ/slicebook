import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { effectScope, nextTick, ref } from 'vue';

import { api, unwrap } from '@/api/client';
import App from '@/App.vue';
import { hear } from '@/fresh';
import { localesKey } from '@/i18n/locales';
import { useLeaving, wouldLose } from '@/leaving';
import { ask, away, watchReach } from '@/reach';
import { router } from '@/router';
import index from '../index.html?raw';
import offline from '../offline.html?raw';
import worker from '../offline/sw.js?raw';
import manifest from '../public/manifest.webmanifest?raw';

import { fail, serve, signedIn } from './server';

/** Nothing answers, as when a phone leaves home. */
const cut = () => vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'));
const answer = (status: number, headers = {}) => new Response(null, { status, headers });
const hide = (hidden: boolean) => {
  vi.spyOn(document, 'hidden', 'get').mockReturnValue(hidden);
  document.dispatchEvent(new Event('visibilitychange'));
};

describe('whether Slicebook can be reached', () => {
  let stop: () => void;
  /** Ask, with the moment that a first failure takes. */
  const asked = async () => {
    const done = ask();
    await vi.advanceTimersByTimeAsync(500);
    await done;
  };
  beforeEach(() => {
    vi.useFakeTimers();
    stop = watchReach();
  });
  afterEach(() => {
    stop();
    vi.useRealTimers();
  });

  it.each<[string, boolean, () => unknown]>([
    ['when nothing answers', true, () => { throw new TypeError('Failed to fetch'); }],
    ['when a proxy says that the server is not there', true, () => answer(502)],
    ['when a tunnel says it', true, () => answer(530)],
    ['but not when its database is in trouble', false, () => answer(503, { 'X-Slicebook-Build': 'index-one.js' })],
    ['nor when a sign-in in front of it is asked for', false, () => answer(401)],
    ['nor when it answers', false, () => answer(200)],
  ])('is out of reach %s', async (_, expected, health) => {
    serve({ 'HEAD /health': health });
    await asked();
    expect(away.value).toBe(expected);
  });

  it('is not out of reach for one failure, such as a phone that changes networks', async () => {
    let times = 0;
    serve({ 'HEAD /health': () => { if (!times++) throw new TypeError('Failed to fetch'); } });
    await asked();
    expect([times, away.value]).toEqual([2, false]);
  });

  it('is out of reach at once when it did not answer for long', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch').mockImplementation(
      () => new Promise((_, fail) => setTimeout(() => fail(new DOMException('', 'TimeoutError')), 8000)),
    );
    const done = ask();
    await vi.advanceTimersByTimeAsync(8000);
    await done;
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(away.value).toBe(true);
  });

  it('asks again until it answers, and not after that', async () => {
    const fetch = cut();
    await asked();
    await vi.advanceTimersByTimeAsync(11_000);
    expect(fetch).toHaveBeenCalledTimes(4);
    const requests = serve({ 'HEAD /health': undefined });
    await vi.advanceTimersByTimeAsync(5000);
    expect(away.value).toBe(false);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(requests).toHaveLength(1);
  });

  it('asks nothing while the page is out of sight, and at once when it is back', async () => {
    const fetch = cut();
    await asked();
    hide(true);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(fetch).toHaveBeenCalledTimes(2);
    serve({ 'HEAD /health': undefined });
    hide(false);
    await vi.advanceTimersByTimeAsync(0);
    expect(away.value).toBe(false);
  });

  it('is asked when a request is lost, once for all of them', async () => {
    const fetch = cut();
    const lost = () => unwrap(api.GET('/api/v1/me')).catch(({ code }) => code);
    expect(await Promise.all([lost(), lost()])).toEqual(['network', 'network']);
    await vi.advanceTimersByTimeAsync(500);
    expect(away.value).toBe(true);
    expect(fetch).toHaveBeenCalledTimes(4);
  });

  it('is not in doubt when the page gave up a request', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch').mockRejectedValue(new DOMException('', 'AbortError'));
    await unwrap(api.GET('/api/v1/me')).catch(() => undefined);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('is not judged by a page that someone leaves, and is asked when it is shown again', async () => {
    const fetch = cut();
    const show = async () => {
      window.dispatchEvent(new Event('pageshow'));
      await vi.advanceTimersByTimeAsync(500);
    };
    await show();
    expect(fetch).not.toHaveBeenCalled();
    window.dispatchEvent(new Event('pagehide'));
    await asked();
    expect(away.value).toBe(false);
    await show();
    expect(away.value).toBe(true);
  });

  it.each(['online', 'offline'])('is asked when the device says that it is %s', async (event) => {
    const requests = serve({ 'HEAD /health': undefined });
    window.dispatchEvent(new Event(event));
    await vi.advanceTimersByTimeAsync(0);
    expect(requests).toHaveLength(1);
    expect(away.value).toBe(false);
  });
});

describe('an open page', () => {
  const routes = { 'GET /session': signedIn(), 'GET /projects': [], 'GET /recent-files': [], 'GET /waiting': [], 'HEAD /health': undefined };
  const body = new DOMWrapper(document.body);
  const cover = () => body.find('dialog');
  const start = async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const wrapper = mount(App, {
      global: { plugins: [pinia, router], provide: { [localesKey as symbol]: { available: ['en'] } } },
      attachTo: document.body,
    });
    // As main.ts does: the page is there before the first answer.
    await router.push({ path: '/', force: true });
    await flushPromises();
    return wrapper;
  };
  const retry = async () => {
    await cover().get('button').trigger('click');
    await flushPromises();
  };

  it('is covered while Slicebook cannot be reached, then shows what is there now', async () => {
    serve(routes);
    const wrapper = await start();
    expect(cover().exists()).toBe(false);
    cut();
    await ask();
    await nextTick();
    expect(cover().get('h1').text()).toBe('Offline');
    expect(cover().attributes('aria-labelledby')).toBe(cover().get('h1').attributes('id'));
    expect((cover().element as HTMLDialogElement).open).toBe(true);
    // The browser would close it for a second Escape.
    (cover().element as HTMLDialogElement).open = false;
    await cover().trigger('close');
    expect((cover().element as HTMLDialogElement).open).toBe(true);
    // Still nothing.
    await retry();
    expect(cover().exists()).toBe(true);
    expect(wrapper.find('nav').exists()).toBe(true);

    const requests = serve(routes);
    await retry();
    expect(cover().exists()).toBe(false);
    expect(requests.map(({ route }) => route)).toEqual(
      expect.arrayContaining(['HEAD /health', 'GET /session', 'GET /projects', 'GET /recent-files']),
    );
  });

  it('keeps what someone was typing', async () => {
    serve(routes);
    await start();
    cut();
    await ask();
    const typing = document.createElement('div');
    typing.setAttribute('role', 'dialog');
    typing.append(document.createElement('form'));
    document.body.append(typing);
    const requests = serve(routes);
    await retry();
    expect(cover().exists()).toBe(false);
    expect(requests.map(({ route }) => route)).toEqual(['HEAD /health']);
    typing.remove();
  });

  it('is loaded whole when the server was updated meanwhile', async () => {
    serve(routes);
    await start();
    cut();
    await ask();
    await nextTick();
    const script = document.createElement('script');
    script.type = 'module';
    script.setAttribute('src', '/assets/index-one.js');
    document.body.append(script);
    const reload = vi.fn();
    const { href, origin, pathname, search, hash, host, protocol } = window.location;
    vi.stubGlobal('location', { href, origin, pathname, search, hash, host, protocol, reload });
    serve({ ...routes, 'HEAD /health': () => answer(200, { 'X-Slicebook-Build': 'index-two.js' }) });
    await retry();
    expect(reload).toHaveBeenCalledOnce();
    hear(answer(200, { 'X-Slicebook-Build': 'index-one.js' }));
    vi.unstubAllGlobals();
  });

  it('starts when nothing answered at first', async () => {
    cut();
    await start();
    await vi.waitFor(() => expect(cover().exists()).toBe(true));
    serve({ ...routes, 'GET /session': { state: 'signed_out' } });
    await retry();
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/sign-in'));
    expect(cover().exists()).toBe(false);
  });

  it('is not covered for an answer that says what is wrong', async () => {
    serve({ ...routes, 'GET /session': fail(503, 'unavailable') });
    const wrapper = await start();
    expect(cover().exists()).toBe(false);
    expect(wrapper.text()).toContain('its database does not respond');
  });
});

it('knows that a file is on its way, until it is there or the page is gone', () => {
  const sending = ref(false);
  const scope = effectScope();
  scope.run(() => useLeaving(sending));
  expect(wouldLose()).toBe(false);
  sending.value = true;
  expect(wouldLose()).toBe(true);
  sending.value = false;
  expect(wouldLose()).toBe(false);
  sending.value = true;
  scope.stop();
  expect(wouldLose()).toBe(false);
});

describe('the script that keeps the offline page', () => {
  const FILES = ['/offline.html', '/assets/offline-one.js'];
  const ORIGIN = 'https://slicebook.example';
  const listeners: Record<string, (event: object) => void> = {};
  const kept = new Map<string, string>();
  const caches = {
    open: vi.fn(async () => ({ addAll: async (all: { url: string }[]) => all.forEach(({ url }) => kept.set(url, `kept ${url}`)) })),
    keys: vi.fn(async () => ['slicebook-old', 'slicebook-now']),
    delete: vi.fn(async () => true),
    match: async (file: string) => kept.get(file),
  };
  const self = {
    location: { origin: ORIGIN },
    addEventListener: (name: string, listener: (event: object) => void) => (listeners[name] = listener),
    skipWaiting: vi.fn(async () => undefined),
    clients: { claim: vi.fn(async () => undefined) },
  };
  const network = vi.fn();
  /** What is given for a request, or nothing when it is left to the browser. */
  const get = (path: string, mode = 'navigate', method = 'GET') => {
    let given: Promise<unknown> | undefined;
    const request = { url: new URL(path, ORIGIN).href, mode, method };
    listeners.fetch?.({ request, respondWith: (one: Promise<unknown>) => (given = one) });
    return given;
  };
  const during = async (name: string) => {
    let done: Promise<unknown> | undefined;
    listeners[name]?.({ waitUntil: (one: Promise<unknown>) => (done = one) });
    await done;
  };

  beforeEach(async () => {
    kept.clear();
    network.mockReset();
    // The names that scripts/build-sw.mjs writes, and those of a browser.
    const Request = class { constructor(readonly url: string) {} };
    new Function('CACHE', 'FILES', 'self', 'caches', 'fetch', 'Request', worker)('slicebook-now', FILES, self, caches, network, Request);
    await during('install');
  });
  afterEach(() => vi.useRealTimers());

  it('keeps the page and what it is made of, and forgets the one before', async () => {
    expect([...kept.keys()]).toEqual(FILES);
    expect(self.skipWaiting).toHaveBeenCalled();
    await during('activate');
    expect(caches.delete.mock.calls).toEqual([['slicebook-old']]);
    expect(self.clients.claim).toHaveBeenCalled();
  });

  it('gives what the server says', async () => {
    const page = answer(200);
    network.mockResolvedValue(page);
    expect(await get('/projects/42')).toBe(page);
    // Ours, or the sign-in of whatever is in front.
    network.mockResolvedValue(answer(500));
    expect(await get('/')).toMatchObject({ status: 500 });
  });

  it('gives the offline page when it says nothing, and keeps nothing else', async () => {
    network.mockRejectedValue(new TypeError('Failed to fetch'));
    expect(await get('/projects/42')).toBe('kept /offline.html');
    network.mockResolvedValue(answer(502));
    expect(await get('/')).toBe('kept /offline.html');
    expect([...kept.keys()]).toEqual(FILES);
  });

  it('does not wait for a minute', async () => {
    vi.useFakeTimers();
    network.mockReturnValue(new Promise(() => undefined));
    const page = get('/');
    await vi.advanceTimersByTimeAsync(8000);
    expect(await page).toBe('kept /offline.html');
  });

  it('gives the failure when it has no page to show', async () => {
    kept.clear();
    network.mockRejectedValue(new TypeError('Failed to fetch'));
    await expect(get('/')).rejects.toThrow('Failed to fetch');
  });

  it('gives the parts of its page without the network', async () => {
    expect(await get('/assets/offline-one.js', 'cors')).toBe('kept /assets/offline-one.js');
    expect(network).not.toHaveBeenCalled();
    // The browser made room.
    kept.clear();
    network.mockResolvedValue('from the server');
    expect(await get('/assets/offline-one.js', 'cors')).toBe('from the server');
  });

  it.each([
    ['what the page asks the server', '/api/v1/projects', 'cors', 'GET'],
    ['downloads', '/api/v1/projects/42/export', 'navigate', 'GET'],
    ['public pages', '/s/token', 'navigate', 'GET'],
    ['other scripts', '/assets/index-one.js', 'cors', 'GET'],
    ['changes', '/offline.html', 'cors', 'POST'],
    ['other sites', 'https://elsewhere.example/offline.html', 'cors', 'GET'],
    ['a form that another part sends', '/shared', 'cors', 'POST'],
  ])('leaves %s to the browser', (_, path, mode, method) => {
    expect(get(path, mode, method)).toBeUndefined();
  });

  describe('when a phone shares files', () => {
    const share = async (...files: File[]) => {
      const form = new FormData();
      for (const file of files) form.append('files', file);
      form.append('files', 'some text');
      let answer: Promise<Response> | undefined;
      let held: Promise<unknown> | undefined;
      const request = { url: `${ORIGIN}/shared`, mode: 'navigate', method: 'POST', formData: async () => form };
      listeners.fetch?.({
        request, respondWith: (one: Promise<Response>) => (answer = one), waitUntil: (one: Promise<unknown>) => (held = one),
      });
      return { answer: await answer, held };
    };
    const take = (data: unknown) => {
      const postMessage = vi.fn();
      listeners.message?.({ data, ports: [{ postMessage }] });
      return postMessage.mock.calls[0]?.[0] as File[] | undefined;
    };
    /** The key in the address of the page that opens. */
    const key = (opened?: Response) => /^\/\?shared=([\w-]{36})$/.exec(opened?.headers.get('Location') ?? '')?.[1];
    // The one of Node wants a whole address.
    beforeEach(() => void vi.spyOn(Response, 'redirect').mockImplementation(
      (url, status) => new Response(null, { status, headers: { Location: String(url) } }),
    ));

    it('opens the home page and gives them once, keeping nothing on the device', async () => {
      const { answer: opened, held } = await share(new File(['solid'], 'arm.stl'), new File([], 'empty.stl'));
      expect([opened?.status, key(opened)]).toEqual([303, expect.any(String)]);
      expect(network).not.toHaveBeenCalled();
      expect([take('something else'), take(null), take('shared')]).toEqual([undefined, undefined, undefined]);
      expect(take({ shared: key(opened) })?.map(({ name }) => name)).toEqual(['arm.stl']);
      await held;
      expect(take({ shared: key(opened) })).toEqual([]);
      expect([...kept.keys()]).toEqual(FILES);
    });

    it('does not hold them for ever', async () => {
      vi.useFakeTimers();
      const { answer: opened, held } = await share(new File(['solid'], 'arm.stl'));
      await vi.advanceTimersByTimeAsync(120_000);
      await held;
      expect(take({ shared: key(opened) })).toEqual([]);
    });

    it('gives those of another site to no page but its own', async () => {
      const { answer: opened } = await share(new File(['solid'], 'unasked.stl'));
      // The site can lead to the application, and does not know the key.
      expect([take({ shared: '' }), take({ shared: 'guess' })]).toEqual([[], []]);
      expect(take({ shared: key(opened) })).toHaveLength(1);
    });

    it('never gives the files of another in the place of those that were shared', async () => {
      const mine = await share(new File(['solid'], 'arm.stl'));
      const other = await share(new File(['solid'], 'unasked.stl'));
      await mine.held;
      expect(key(mine.answer)).not.toBe(key(other.answer));
      expect(take({ shared: key(mine.answer) })).toEqual([]);
      expect(take({ shared: key(other.answer) })?.map(({ name }) => name)).toEqual(['unasked.stl']);
    });
  });
});

it('tells phones what can be shared with the application', () => {
  const { action, method, params } = (JSON.parse(manifest) as {
    share_target: { action: string; method: string; params: { files: { name: string; accept: string[] }[] } };
  }).share_target;
  // The address and the name that the script waits for.
  expect(worker).toContain(`'${action}'`);
  expect([method, params.files.map(({ name }) => name)]).toEqual(['POST', ['files']]);
  // Phones do not know the type of most of these files.
  expect(params.files[0]?.accept).toEqual(expect.arrayContaining(['application/octet-stream', '.stl', '.3mf', '.gcode']));
});

describe('the bars of a phone', async () => {
  const { default: css } = await import('@/styles/tokens.css?raw');
  const [, light = '', dark = ''] = /--surface-page: light-dark\((#\w+), (#\w+)\)/.exec(css) ?? [];

  it.each([['index.html', index], ['offline.html', offline]])('have the colour of the page in %s', (_, html) => {
    const page = new DOMParser().parseFromString(html, 'text/html');
    const bars = [...page.querySelectorAll('meta[name="theme-color"]')].map((bar) => bar.getAttribute('content'));
    expect(bars).toEqual([light, dark]);
  });

  it('and so does the screen that opens the application', () => {
    expect(JSON.parse(manifest)).toMatchObject({ background_color: light, theme_color: light });
  });
});
