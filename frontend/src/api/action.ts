import { ref } from 'vue';

import { ApiFailure, type ErrorCode } from './client';

/** The state of something the user asked for: under way, and why it failed. */
export function useAction() {
  const busy = ref(false);
  const error = ref<ErrorCode>();

  /** Do the work, and tell whether it succeeded. */
  async function run(work: () => Promise<unknown>): Promise<boolean> {
    busy.value = true;
    error.value = undefined;
    try {
      await work();
      return true;
    } catch (failure) {
      error.value = failure instanceof ApiFailure ? failure.code : 'internal';
      return false;
    } finally {
      busy.value = false;
    }
  }

  return { busy, error, run };
}
