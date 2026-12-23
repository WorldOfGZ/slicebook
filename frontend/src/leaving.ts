import { onScopeDispose, type Ref, watch } from 'vue';

let onTheWay = 0;

/** Whether someone is writing in a window. */
export const isTyping = () => !!document.querySelector('[role="dialog"] form');
/** Whether something would be lost if the page was loaded again. */
export const wouldLose = () => onTheWay > 0 || isTyping();

/**
 * Have the browser ask before the page is closed, for as long as something is on its way. The
 * words are its own, and browsers on an iPhone never ask.
 */
export function useLeaving(sending: Ref<boolean>): void {
  const ask = (event: BeforeUnloadEvent) => event.preventDefault();
  let counted = false;
  function set(now: boolean): void {
    if (now === counted) return;
    counted = now;
    onTheWay += now ? 1 : -1;
    if (now) window.addEventListener('beforeunload', ask);
    else window.removeEventListener('beforeunload', ask);
  }
  watch(sending, set, { flush: 'sync' });
  onScopeDispose(() => set(false));
}
