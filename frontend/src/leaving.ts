import { onScopeDispose, type Ref, watch } from 'vue';

/**
 * Have the browser ask before the page is closed, for as long as something is on its way. The
 * words are its own, and browsers on an iPhone never ask.
 */
export function useLeaving(sending: Ref<boolean>): void {
  const ask = (event: BeforeUnloadEvent) => event.preventDefault();
  const forget = () => window.removeEventListener('beforeunload', ask);
  watch(sending, (now) => (now ? window.addEventListener('beforeunload', ask) : forget()), { flush: 'sync' });
  onScopeDispose(forget);
}
