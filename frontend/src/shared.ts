/** What the address of the page says when someone has just shared files with Slicebook. */
const MARK = 'shared';
/** The script of the browser that holds them answers at once, or was stopped. */
const PATIENCE = 5_000;

let files: Promise<File[] | undefined> | undefined;

async function take(): Promise<File[]> {
  const { active } = await navigator.serviceWorker.ready;
  const { port1, port2 } = new MessageChannel();
  const answer = new Promise<File[]>((resolve) => {
    port1.onmessage = ({ data }: MessageEvent<File[]>) => resolve(data);
  });
  active?.postMessage('shared', [port2]);
  return answer;
}

/**
 * Fetch the files that a phone shared, before anything else: someone may have to sign in first, and
 * they only wait for a while (offline/sw.js).
 *
 * Any site can send a form to this address, with a file of its own in it. Only the installed
 * application is what a phone shares with: elsewhere, nothing is taken.
 */
export function watchShared(): void {
  if (!new URLSearchParams(window.location.search).has(MARK) || !('serviceWorker' in navigator)) return;
  if (!window.matchMedia('(display-mode: standalone)').matches) return;
  const tooLong = new Promise<undefined>((resolve) => setTimeout(resolve, PATIENCE));
  files = Promise.race([take(), tooLong]);
}

/** The shared files, once. An empty list when they got lost, and nothing when there were none. */
export async function takeShared(): Promise<File[] | undefined> {
  const asked = files;
  files = undefined;
  return asked && ((await asked) ?? []);
}
