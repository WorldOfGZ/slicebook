/* global CACHE, FILES */
// Gives the offline page when Slicebook does not answer, instead of the one of the browser. Nothing of the
// library is ever kept here (docs/adr/0033): what is on the screen always comes from the server.
//
// scripts/build-sw.mjs writes the two names above: CACHE changes with the page, FILES is what it is made of.

const PAGE = '/offline.html';
/** One that is not there would let people wait for a minute. The page asks again by itself. */
const PATIENCE = 8_000;
/** What a proxy says in the place of a server that is not there, or Cloudflare with numbers of its own. */
const isSilent = (status) => [502, 503, 504].includes(status) || status >= 520;

/** Whatever the request looks like: a file has the same content for everyone. */
const kept = (file) => caches.match(file, { ignoreVary: true });

async function keep() {
  const cache = await caches.open(CACHE);
  await cache.addAll(FILES.map((file) => new Request(file, { cache: 'no-cache' })));
  await self.skipWaiting();
}

async function takeOver() {
  const names = await caches.keys();
  await Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name)));
  await self.clients.claim();
}

async function open(request) {
  const asked = fetch(request);
  const tooLong = new Promise((resolve) => setTimeout(resolve, PATIENCE));
  const answer = await Promise.race([asked.catch(() => undefined), tooLong]);
  if (answer && !isSilent(answer.status)) return answer;
  return (await kept(PAGE)) ?? asked;
}

self.addEventListener('install', (event) => event.waitUntil(keep()));
self.addEventListener('activate', (event) => event.waitUntil(takeOver()));
self.addEventListener('fetch', (event) => {
  const { request } = event;
  const { origin, pathname } = new URL(request.url);
  if (request.method !== 'GET' || origin !== self.location.origin) return;
  if (request.mode === 'navigate') {
    // Downloads come from the API. Public pages are for visitors, whose device keeps nothing.
    if (!/^\/(api|s)\//.test(pathname)) event.respondWith(open(request));
  } else if (FILES.includes(pathname)) {
    event.respondWith(kept(pathname).then((found) => found ?? fetch(request)));
  }
});
