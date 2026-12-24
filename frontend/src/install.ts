import { computed, ref, shallowRef } from 'vue';

import { connection } from '@/browser';

/** What Chrome, Edge and their family give to a page that they can install. */
interface InstallEvent extends Event {
  prompt(): Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

const offer = shallowRef<InstallEvent>();
const installed = ref(false);

/** Safari never offers it, and an iPad says that it is a Mac. */
const isApple = () =>
  /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);

/** How Slicebook becomes an application on this device: by itself, or by the menu of the browser. */
export const installing = computed(() => {
  if (installed.value) return 'done';
  if (offer.value) return 'offered';
  if (isApple()) return 'apple';
  return connection() === 'clear' ? 'clear' : 'menu';
});

/** Browsers say it early, and once: to call before anything that takes time. */
export function watchInstall(): void {
  installed.value = window.matchMedia('(display-mode: standalone)').matches;
  window.addEventListener('beforeinstallprompt', (event) => {
    // The settings offer it: nothing opens by itself.
    event.preventDefault();
    offer.value = event as InstallEvent;
  });
  window.addEventListener('appinstalled', () => {
    installed.value = true;
    offer.value = undefined;
  });
}

/** Have the browser ask. It only does once for each time that it said so. */
export async function install(): Promise<void> {
  const asked = offer.value;
  offer.value = undefined;
  await asked?.prompt();
}

/**
 * Keep the page that says that Slicebook cannot be reached (offline/sw.js), and nothing else. Browsers
 * only allow it over HTTPS or on the computer of the server: elsewhere they show a page of their own.
 */
export async function keepAwayPage(): Promise<void> {
  if (!('serviceWorker' in navigator)) return;
  try {
    await navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' });
  } catch {
    // Refused by the browser, or a sign-in in front of the server: at the next visit.
  }
}
