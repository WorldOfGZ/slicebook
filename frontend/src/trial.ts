import { onBeforeUnmount, type Ref, ref } from 'vue';

const PAUSE = 300;

/**
 * What the server makes of a form that is being typed, asked after a short pause. Only the answer
 * to the last question counts: another one comes too late to be shown.
 */
export function useTrial<T>(question: () => Promise<T>) {
  const answer = ref() as Ref<T | undefined>;
  let pause = 0;
  let last = 0;

  function stop(): void {
    clearTimeout(pause);
    last += 1;
  }

  async function ask(number: number): Promise<void> {
    let found: T | undefined;
    try {
      found = await question();
    } catch {
      // Not typed to the end yet: saving says what is wrong.
    }
    if (number === last) answer.value = found;
  }

  function start(): void {
    stop();
    const number = last;
    pause = window.setTimeout(() => void ask(number), PAUSE);
  }

  onBeforeUnmount(stop);
  return { answer, start, stop };
}
