import { computed } from 'vue';

import type { VersionState } from '@/api/client';
import { usePreferences } from '@/stores/preferences';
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
export function unread({ installed, available }: VersionState, read: string | null): News | undefined {
  const version = available ?? installed;
  if (read === null ? !available : !isNewer(version, read)) return undefined;
  return { kind: available ? 'available' : 'news', version };
}

/** For the label at the top of the pages: it goes away once it was read. */
export function useNews() {
  const session = useSession();
  const preferences = usePreferences();
  return computed(() => session.version && unread(session.version, preferences.news));
}
