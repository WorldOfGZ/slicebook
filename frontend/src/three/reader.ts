import { Refused } from './refused';
import type { Compared, Loaded, Question, Source } from './worker';

type Reply = {
  id: number; result?: unknown; error?: string; share?: number;
  /** The file that the server did not give. */
  refused?: ConstructorParameters<typeof Refused>;
};
type Tell = (share: number) => void;

/** Without any news for this long, in ms, the work has stopped. Phones do that without a word. */
const SILENCE = 10_000;
/** The first answer comes at once, unless the worker is gone or has something else to finish. */
const GONE = 3_000;

/** One question to the worker, which starts the first time an object is shown. */
interface Asked {
  resolve: (value: never) => void;
  reject: (error: Error) => void;
  tell: Tell;
  /** The worker still works, for this question or for another one. */
  alive: () => void;
}
class Stopped extends Error {}
/** Stopped on purpose: there is no reason to try again. */
class Abandoned extends Error {}
let worker: Worker | undefined;
let last = 0;
const waiting = new Map<number, Asked>();

function start(): Worker {
  const started = new Worker(new URL('./reader.worker.ts', import.meta.url), { type: 'module' });
  started.addEventListener('message', ({ data }: MessageEvent<Reply>) => {
    // It does one thing at a time: what it says of one question is news for those that wait behind.
    for (const { alive } of waiting.values()) alive();
    const asked = waiting.get(data.id);
    if (data.share !== undefined) {
      asked?.tell(data.share);
      return;
    }
    waiting.delete(data.id);
    if (data.refused) asked?.reject(new Refused(...data.refused));
    else if (data.error) asked?.reject(new Error(data.error));
    else asked?.resolve(data.result as never);
  });
  started.addEventListener('error', () => stop('the worker failed'));
  return started;
}

/** Give up on everything the worker had to do. The next question starts another one. */
function stop(reason: string, Cause: new (reason: string) => Error = Stopped): void {
  worker?.terminate();
  worker = undefined;
  const lost = [...waiting.values()];
  waiting.clear();
  for (const { reject } of lost) reject(new Cause(reason));
}

function ask<T>(question: Question, tell: Tell = () => undefined): Promise<T> {
  // A new worker also has to download and read its own code.
  let patience = worker && !waiting.size ? GONE : SILENCE;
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
  const alive = () => {
    patience = SILENCE;
    watch();
  };
  const answer = new Promise<T>((resolve, reject) => {
    waiting.set(id, { resolve, reject, tell, alive });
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

/** Objects ready to be drawn, the last one shown at the end. */
const ready = new Map<string, Loaded>();
/** Memory for them, in bytes. A phone closes a page that takes too much. */
const room = () => (window.matchMedia('(pointer: coarse)').matches ? 100e6 : 400e6);
const weigh = ({ positions, normals, colors }: Loaded) =>
  positions.byteLength + normals.byteLength + (colors?.byteLength ?? 0);

function keep(key: string, object: Loaded): void {
  ready.delete(key);
  ready.set(key, object);
  let total = [...ready.values()].reduce((sum, one) => sum + weigh(one), 0);
  for (const [old, one] of ready) {
    if (total <= room() || old === key) return;
    ready.delete(old);
    total -= weigh(one);
  }
}

/** Files that are on their way to the screen. */
const wanted = new Set<string>();

/** An object of a file, at once when it was shown a moment ago. */
export async function load(source: Source, tell?: Tell): Promise<Loaded> {
  const key = `${source.url}#${source.plate ?? ''}`;
  const known = ready.get(key);
  if (known) {
    keep(key, known);
    return known;
  }
  // Nobody waits any more for the object before: its file must not take the network and the memory.
  const others = [...wanted].filter((url) => url !== source.url);
  if (others.length && !wanted.has(source.url)) {
    wanted.clear();
    stop('something else is asked for', Abandoned);
  }
  wanted.add(source.url);
  try {
    const object = await insist<Loaded>({ kind: 'load', source }, tell);
    // Its light copy is for the server, and only once.
    keep(key, { ...object, light: undefined });
    return object;
  } finally {
    wanted.delete(source.url);
  }
}

/** The light copy of an object that nobody looks at, or nothing when it does not need one. */
export async function prepare(source: Source): Promise<Uint8Array | undefined> {
  return (await insist<Loaded>({ kind: 'load', source })).light;
}
export const compare = (source: Source, previous: Source, tell: Tell) =>
  insist<Compared>({ kind: 'compare', source, previous }, tell);
