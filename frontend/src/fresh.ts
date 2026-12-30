import { within } from '@/browser';

/**
 * A page that is open while the server is updated stays the one of the version before, and the parts
 * that it did not load yet are gone. The server says with each answer which build it has: once it is
 * another one, the next page is loaded whole.
 */
let late = false;

/** The build of this page: the name of the script that started it. None in development. */
const own = () =>
  /\/assets\/([^/]+)$/.exec(document.querySelector<HTMLScriptElement>('script[type="module"][src]')?.src ?? '')?.[1];

export function hear({ headers }: Response): void {
  const served = headers.get('X-Slicebook-Build');
  const mine = own();
  if (served && mine) late = served !== mine;
}

/** Whether this page is the one of another version. */
export const isLate = () => late;

/** The same, once the server was asked. When it does not answer, the page on screen is better than none. */
export async function askWhetherLate(address: string): Promise<boolean> {
  try {
    hear(await fetch(address, { method: 'HEAD', cache: 'no-store', redirect: 'manual' }));
  } catch {
    return false;
  }
  return late;
}

const asking = new WeakSet<Error>();

/** Whether it is a part of the page that is missing, and nobody knows yet if that is to be expected. */
export const isAsking = (problem: unknown) => asking.has(problem as Error);

/**
 * When a part of the page is not there any more, load the page whole. `target` is where to, and
 * `otherwise` gets the problem when it is not because of an update.
 */
export function watchParts(address: string, target: () => string, otherwise?: (problem: Error) => void): void {
  window.addEventListener('vite:preloadError', ({ payload }) => {
    asking.add(payload);
    void askWhetherLate(address).then((gone) => {
      if (gone) return window.location.assign(within(target()));
      asking.delete(payload);
      otherwise?.(payload);
    });
  });
}
