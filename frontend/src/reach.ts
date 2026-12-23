import { ref } from 'vue';

import { connection } from '@/api/client';
import { hear } from '@/fresh';

/**
 * Whether Slicebook can be reached from here. When it cannot, the page says so instead of showing
 * what may have changed since (docs/adr/0033).
 */
const HEALTH = '/api/v1/health';
/** A busy server takes its time. One that is not there would let people wait for a minute. */
const PATIENCE = 8_000;
/** One failure proves nothing: a phone changes networks, and a page that someone leaves gives up its requests. */
const DOUBT = 500;
/** How often it is asked again until it answers. */
const PACE = 5_000;
/** What a proxy says in the place of a server that is not there, or Cloudflare with numbers of its own. */
const isSilent = (status: number) => [502, 503, 504].includes(status) || status >= 520;

export const away = ref(false);

async function answers(): Promise<boolean> {
  try {
    const answer = await fetch(HEALTH, {
      method: 'HEAD',
      cache: 'no-store',
      redirect: 'manual',
      signal: AbortSignal.timeout(PATIENCE),
    });
    hear(answer);
    // Ours says which build it has, even when its database is in trouble.
    return answer.headers.has('X-Slicebook-Build') || !isSilent(answer.status);
  } catch {
    return false;
  }
}

async function isThere(): Promise<boolean> {
  const asked = performance.now();
  if (await answers()) return true;
  // Already out of reach, or waited for long enough.
  if (away.value || performance.now() - asked > DOUBT) return false;
  await new Promise((resolve) => setTimeout(resolve, DOUBT));
  return answers();
}

let asking: Promise<void> | undefined;
let timer = 0;

/** Ask the server, then again and again until it answers. */
export function ask(): Promise<void> {
  asking ??= isThere().then((there) => {
    asking = undefined;
    away.value = !there;
    wait();
  });
  return asking;
}

/** Nobody waits for a page that is out of sight: it asks when it comes back. */
const look = () => void (document.hidden || ask());

export function wait(): void {
  clearTimeout(timer);
  if (away.value) timer = window.setTimeout(look, PACE);
}

/** Ask whenever there is a doubt. Returns how to stop. */
export function watchReach(): () => void {
  window.addEventListener('online', look);
  window.addEventListener('offline', look);
  document.addEventListener('visibilitychange', look);
  connection.onLost = look;
  return () => {
    window.removeEventListener('online', look);
    window.removeEventListener('offline', look);
    document.removeEventListener('visibilitychange', look);
    connection.onLost = undefined;
    clearTimeout(timer);
    away.value = false;
  };
}
