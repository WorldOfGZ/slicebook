import { defineStore } from 'pinia';
import { computed, ref } from 'vue';

import { useAction } from '@/api/action';
import { type Account, api, connection, type SessionState, unwrap, type VersionState } from '@/api/client';
import { follow, stillOpen } from '@/pages';

/** Who uses this browser. Unknown until the server has answered once. */
export const useSession = defineStore('session', () => {
  const state = ref<SessionState['state']>();
  const account = ref<Account>();
  /** Whether prints can be written down here, and whether any was. */
  const journal = ref<SessionState['journal']>('off');
  /** Whether something is to be printed. */
  const planned = ref(false);
  /** Whether there is any article to share between projects. */
  const articles = ref(false);
  /** Whether nobody else has an account: nothing then speaks of other people. */
  const alone = ref(false);
  /** Whether this browser stays signed in once Slicebook is closed. */
  const kept = ref(false);
  /** Where visitors reach this instance, when an administrator said so. */
  const publicAddress = ref<string>();
  /** Whether public links can be made. Unset until an administrator says. */
  const sharing = ref<NonNullable<SessionState['sharing']>>('unset');
  /** Who answers for this instance, when an administrator said so. */
  const contact = ref('');
  /** What the integrations that are switched on can do. */
  const features = ref<NonNullable<SessionState['features']>>([]);
  /** The version in use, and the next one. Only told to administrators. */
  const version = ref<VersionState>();
  /** Whether the sign-in in front of the server has ended, and nobody put it off. */
  const front = ref(false);
  let postponed = false;
  const { busy, error, run } = useAction();

  let unfollow: (() => void) | undefined;

  /** Someone who does not stay signed in is signed out with the last page. */
  function watchPages(on: boolean): void {
    if (on === !!unfollow) return;
    unfollow?.();
    unfollow = on ? follow(() => void api.GET('/api/v1/me').catch(() => undefined)) : undefined;
  }

  function apply(next: Pick<SessionState, 'state'> & Partial<SessionState>): void {
    watchPages(next.state === 'signed_in' && next.kept === false);
    state.value = next.state;
    account.value = next.account ?? undefined;
    journal.value = next.journal ?? 'off';
    planned.value = next.planned ?? false;
    articles.value = next.articles ?? false;
    kept.value = next.kept ?? false;
    alone.value = next.alone ?? false;
    features.value = next.features ?? [];
    publicAddress.value = next.public_address ?? undefined;
    sharing.value = next.sharing ?? 'unset';
    contact.value = next.contact ?? '';
    version.value = next.version ?? undefined;
    connection.csrfToken = next.csrf_token ?? undefined;
    front.value = postponed = false;
  }

  async function load(): Promise<void> {
    await run(async () => {
      const next = await unwrap(api.GET('/api/v1/session'));
      if (state.value || next.state !== 'signed_in' || next.kept !== false || stillOpen()) {
        apply(next);
        return;
      }
      // Slicebook was closed since: this may be someone else.
      connection.csrfToken = next.csrf_token ?? undefined;
      await signOut();
    });
  }

  function forget(): void {
    apply({ state: 'signed_out' });
  }
  connection.onSignedOut = forget;
  connection.onFrontSignIn = () => (front.value = !postponed);

  /** Say it no more until it was solved: pages also ask the server by themselves. */
  function postpone(): void {
    front.value = false;
    postponed = true;
  }

  async function signOut(): Promise<void> {
    await unwrap(api.DELETE('/api/v1/session'));
    forget();
  }

  /** The password, asked again by the server. Whoever waits for it goes on, or gives up. */
  const confirming = ref(false);
  let waiting: ((confirmed: boolean) => void)[] = [];
  function answer(confirmed: boolean): void {
    confirming.value = false;
    for (const go of waiting) go(confirmed);
    waiting = [];
  }
  connection.onConfirm = () => {
    confirming.value = true;
    return new Promise((resolve) => waiting.push(resolve));
  };

  return {
    state,
    account,
    journal,
    planned,
    articles,
    kept,
    alone,
    publicAddress,
    sharing,
    contact,
    features,
    version,
    front,
    postpone,
    confirming,
    answer,
    isAdmin: computed(() => account.value?.role === 'admin'),
    /** Whether an integration knows the spools, and this account may use them. */
    spools: computed(() => features.value.includes('filament_source') && account.value?.role !== 'viewer'),
    busy,
    error,
    apply,
    load,
    signOut,
    forget,
  };
});
