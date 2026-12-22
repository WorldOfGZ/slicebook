import { defineStore } from 'pinia';
import { computed, ref } from 'vue';

import { useAction } from '@/api/action';
import { type Account, api, connection, type SessionState, unwrap, type VersionState } from '@/api/client';

/** Who uses this browser. Unknown until the server has answered once. */
export const useSession = defineStore('session', () => {
  const state = ref<SessionState['state']>();
  const account = ref<Account>();
  /** Whether prints can be written down here, and whether any was. */
  const journal = ref<SessionState['journal']>('off');
  /** Where visitors reach this instance, when an administrator said so. */
  const publicAddress = ref<string>();
  /** What the integrations that are switched on can do. */
  const features = ref<NonNullable<SessionState['features']>>([]);
  /** The version in use, and the next one. Only told to administrators. */
  const version = ref<VersionState>();
  const { busy, error, run } = useAction();

  function apply(next: Pick<SessionState, 'state'> & Partial<SessionState>): void {
    state.value = next.state;
    account.value = next.account ?? undefined;
    journal.value = next.journal ?? 'off';
    features.value = next.features ?? [];
    publicAddress.value = next.public_address ?? undefined;
    version.value = next.version ?? undefined;
    connection.csrfToken = next.csrf_token ?? undefined;
  }

  async function load(): Promise<void> {
    await run(async () => apply(await unwrap(api.GET('/api/v1/session'))));
  }

  function forget(): void {
    apply({ state: 'signed_out' });
  }
  connection.onSignedOut = forget;

  async function signOut(): Promise<void> {
    await unwrap(api.DELETE('/api/v1/session'));
    forget();
  }

  return {
    state,
    account,
    journal,
    publicAddress,
    features,
    version,
    isAdmin: computed(() => account.value?.role === 'admin'),
    busy,
    error,
    apply,
    load,
    signOut,
    forget,
  };
});
