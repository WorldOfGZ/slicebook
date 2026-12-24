import { Refused } from './refused';
import type { Surface } from './surface';
import { answer, type Question } from './worker';

/** The memory of a phone is small: hand the results over rather than copying them. */
function buffersOf(result: object): ArrayBuffer[] {
  const values = Object.values(result).flatMap((value) =>
    ArrayBuffer.isView(value) || typeof value !== 'object' ? [value] : Object.values(value as Surface),
  );
  return values.filter(ArrayBuffer.isView).map(({ buffer }) => buffer as ArrayBuffer);
}

// Reading a large file takes seconds, during which the page must still answer.
self.addEventListener('message', async (event: MessageEvent<{ id: number; question: Question }>) => {
  const { id, question } = event.data;
  let last = -Infinity;
  let known = 0;
  const tell = (share: number) => {
    known = share;
    // Also tells the page that the work goes on.
    if (performance.now() - last < 200) return;
    last = performance.now();
    self.postMessage({ id, share });
  };
  // At once: without this answer, the page knows that a phone has stopped this worker.
  tell(0);
  // While a file comes from the server, only this says so.
  const pulse = setInterval(() => tell(known), 1000);
  try {
    const result = await answer(question, tell);
    self.postMessage({ id, result }, { transfer: buffersOf(result) });
  } catch (cause) {
    // An error loses its kind on the way to the page.
    const refused = cause instanceof Refused ? [cause.url, cause.status, cause.code] : undefined;
    self.postMessage({ id, error: String(cause), refused });
  } finally {
    clearInterval(pulse);
  }
});
