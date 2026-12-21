import { afterEach, beforeEach, expect, it, vi } from 'vitest';

/** A worker that only does what the test says. */
class PretendWorker extends EventTarget {
  static all: PretendWorker[] = [];
  asked: { id: number; question: { kind: string } }[] = [];
  terminate = vi.fn();
  constructor() {
    super();
    PretendWorker.all.push(this);
  }
  postMessage(message: PretendWorker['asked'][number]) {
    this.asked.push(message);
  }
  say(data: object) {
    this.dispatchEvent(new MessageEvent('message', { data: { id: this.asked.at(-1)?.id, ...data } }));
  }
}
const SOURCE = { url: '/1', format: 'stl' as const };
const first = () => PretendWorker.all[0] as PretendWorker;

beforeEach(() => {
  vi.resetModules();
  PretendWorker.all = [];
  vi.stubGlobal('Worker', PretendWorker);
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it('passes answers and refusals on', async () => {
  const { load } = await import('@/three/reader');
  const good = load(SOURCE);
  first().say({ result: 'object' });
  expect(await good).toBe('object');
  const bad = load(SOURCE);
  first().say({ error: 'nothing to show' });
  await expect(bad).rejects.toThrow('nothing to show');
  expect(PretendWorker.all).toHaveLength(1);
});

it('tries again when a phone stops the worker without a word, then gives up', async () => {
  const { compare } = await import('@/three/reader');
  const tell = vi.fn();
  const result = compare(SOURCE, SOURCE, tell).catch((cause: Error) => cause.message);
  await vi.advanceTimersByTimeAsync(10_000);
  first().say({ share: 0.4 });
  expect(tell).toHaveBeenCalledWith(0.4);
  // Any news gives it more time.
  await vi.advanceTimersByTimeAsync(10_000);
  expect(first().terminate).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(10_000);
  expect(first().terminate).toHaveBeenCalled();
  expect(PretendWorker.all).toHaveLength(2);
  await vi.advanceTimersByTimeAsync(20_000);
  expect(await result).toBe('no news from the worker');
});

it('does not count the time spent in the background', async () => {
  const { load } = await import('@/three/reader');
  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
  const result = load(SOURCE);
  await vi.advanceTimersByTimeAsync(60_000);
  hidden.mockReturnValue(false);
  document.dispatchEvent(new Event('visibilitychange'));
  await vi.advanceTimersByTimeAsync(10_000);
  first().say({ result: 'object' });
  expect(await result).toBe('object');
});

it('starts another worker after a failure', async () => {
  const { load } = await import('@/three/reader');
  const lost = load(SOURCE);
  first().dispatchEvent(new Event('error'));
  await expect(lost).rejects.toThrow('failed');
  void load(SOURCE).catch(() => undefined);
  expect(PretendWorker.all).toHaveLength(2);
});
