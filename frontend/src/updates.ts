import { computed, onBeforeUnmount, watchEffect } from 'vue';

import { api, unwrap, type VersionState } from '@/api/client';
import { useSession } from '@/stores/session';

const numbers = (version: string) => /^(\d+)\.(\d+)\.(\d+)/.exec(version)?.slice(1).map(Number) ?? [0, 0, 0];

export function isNewer(version: string, than: string): boolean {
  const [one, other] = [numbers(version), numbers(than)];
  const at = one.findIndex((part, index) => part !== other[index]);
  return at >= 0 && (one[at] ?? 0) > (other[at] ?? 0);
}

/** Built from the sources, not from a release. */
export const isDevelopment = (version: string) => version.endsWith('-dev');

export interface News {
  /** One that can be installed, or the one in use since it was updated. */
  kind: 'available' | 'news';
  version: string;
}

/** What was not read yet. Someone who has just arrived is only told of what comes next. */
export function unread({ installed, available, read }: VersionState): News | undefined {
  const version = available ?? installed;
  if (read === null ? !available : !isNewer(version, read)) return undefined;
  return { kind: available ? 'available' : 'news', version };
}

/** For the label at the top of the pages: it goes away once it was read, on this device or on another one. */
export function useNews() {
  const session = useSession();
  return computed(() => session.version && unread(session.version));
}

/** Say no more of this version, whichever device this person uses next. */
export function markRead(version: string): void {
  const { version: known } = useSession();
  if (!known || (known.read !== null && !isNewer(version, known.read))) return;
  known.read = version;
  // Without an answer, it is only told once more.
  void unwrap(api.POST('/api/v1/updates/read', { body: { version } })).catch(() => undefined);
}

/** Each browser remembered it for itself, until 0.3.0: it gives what it knows, once. */
function remembered(): string | null {
  const key = 'slicebook.news';
  try {
    const version = localStorage.getItem(key);
    localStorage.removeItem(key);
    return version;
  } catch {
    // Storage can be blocked by the browser.
    return null;
  }
}

/** The same, for the menu: it is on every page, once. */
export function followNews() {
  const session = useSession();
  const news = useNews();

  watchEffect(() => {
    const { installed, available, read } = session.version ?? {};
    if (!installed) return;
    const before = remembered();
    if (before) markRead(before);
    // Someone who has just arrived did not miss anything.
    else if (read === null && !available) markRead(installed);
  });

  /** It may have been read elsewhere while this page was out of sight. */
  async function look(): Promise<void> {
    if (document.hidden || !news.value) return;
    const next = await unwrap(api.GET('/api/v1/session')).catch(() => undefined);
    if (next?.version) session.version = next.version;
  }
  document.addEventListener('visibilitychange', look);
  onBeforeUnmount(() => document.removeEventListener('visibilitychange', look));
  return news;
}
