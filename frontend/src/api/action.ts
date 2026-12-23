import { ref } from 'vue';

import { ApiFailure, connection, type ErrorCode } from './client';

/** The state of something the user asked for: under way, and why it failed. */
export function useAction() {
  const busy = ref(false);
  const error = ref<ErrorCode>();

  /** Do the work, again if it only takes the password, and tell whether it succeeded. */
  async function run(work: () => Promise<unknown>): Promise<boolean> {
    busy.value = true;
    error.value = undefined;
    try {
      try {
        await work();
      } catch (failure) {
        const asked = failure instanceof ApiFailure && failure.code === 'confirm_password';
        if (!asked || !(await connection.onConfirm?.())) throw failure;
        await work();
      }
      return true;
    } catch (failure) {
      error.value = failure instanceof ApiFailure ? failure.code : 'internal';
      // A mistake of ours: the screen only says that something went wrong.
      if (error.value === 'internal') connection.onProblem?.(failure);
      return false;
    } finally {
      busy.value = false;
    }
  }

  return { busy, error, run };
}
