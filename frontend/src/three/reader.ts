import type { Compared, Loaded, Question, Source } from './worker';

type Reply = { id: number; result?: unknown; error?: string; share?: number };
type Tell = (share: number) => void;

/** Without any news for this long, in ms, the work has stopped. Phones do that without a word. */
const SILENCE = 10_000;
/** The first answer comes at once, unless the worker is gone. */
const GONE = 3_000;

/** One question to the worker, which starts the first time an object is shown. */
interface Asked {
  resolve: (value: never) => void;
  reject: (error: Error) => void;
  tell: Tell;
}
class Stopped extends Error {}
let worker: Worker | undefined;
let last = 0;
const waiting = new Map<number, Asked>();

function start(): Worker {
  const started = new Worker(new URL('./reader.worker.ts', import.meta.url), { type: 'module' });
  started.addEventListener('message', ({ data }: MessageEvent<Reply>) => {
    const asked = waiting.get(data.id);
    if (data.share !== undefined) {
      asked?.tell(data.share);
      return;
    }
    waiting.delete(data.id);
    if (data.error) asked?.reject(new Error(data.error));
    else asked?.resolve(data.result as never);
  });
  started.addEventListener('error', () => stop('the worker failed'));
  return started;
}

/** Give up on everything the worker had to do. The next question starts another one. */
function stop(reason: string): void {
  worker?.terminate();
  worker = undefined;
  const lost = [...waiting.values()];
  waiting.clear();
  for (const { reject } of lost) reject(new Stopped(reason));
}

function ask<T>(question: Question, tell: Tell = () => undefined): Promise<T> {
  // A new worker also has to download and read its own code.
  let patience = worker ? GONE : SILENCE;
  worker ??= start();
  last += 1;
  const id = last;
  let timer = 0;
  const watch = () => {
    clearTimeout(timer);
    // The time spent in the background does not count: phones suspend everything there.
    timer = window.setTimeout(() => {
      if (document.hidden) watch();
      else stop('no news from the worker');
    }, patience);
  };
  const news = (share: number) => {
    patience = SILENCE;
    watch();
    tell(share);
  };
  const answer = new Promise<T>((resolve, reject) => {
    waiting.set(id, { resolve, reject, tell: news });
    worker?.postMessage({ id, question });
    watch();
    document.addEventListener('visibilitychange', watch);
  });
  return answer.finally(() => {
    clearTimeout(timer);
    document.removeEventListener('visibilitychange', watch);
  });
}

/** Ask twice: a phone may have stopped the first worker while the page was away. */
async function insist<T>(question: Question, tell?: Tell): Promise<T> {
  try {
    return await ask<T>(question, tell);
  } catch (cause) {
    if (!(cause instanceof Stopped)) throw cause;
    return ask<T>(question, tell);
  }
}

export const load = (source: Source) => insist<Loaded>({ kind: 'load', source });
export const compare = (source: Source, previous: Source, tell: Tell) =>
  insist<Compared>({ kind: 'compare', source, previous }, tell);
