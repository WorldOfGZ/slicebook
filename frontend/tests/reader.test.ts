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
const OTHER = { url: '/2', format: 'stl' as const };
/** An object that takes this much memory, in millions of bytes. */
const object = (size = 0) => ({ positions: { byteLength: size * 1e6 }, normals: { byteLength: 0 } });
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
  first().say({ result: object() });
  expect(await good).toEqual(object());
  const bad = load(OTHER);
  first().say({ error: 'nothing to show' });
  await expect(bad).rejects.toThrow('nothing to show');
  expect(PretendWorker.all).toHaveLength(1);
});

it('tries again when a phone stops the worker without a word, then gives up', async () => {
  const { compare, load } = await import('@/three/reader');
  // This worker has proved that it works.
  void load(SOURCE);
  first().say({ result: object() });
  const tell = vi.fn();
  const result = compare(SOURCE, SOURCE, tell).catch((cause: Error) => cause.message);
  await vi.advanceTimersByTimeAsync(2_000);
  first().say({ share: 0.4 });
  expect(tell).toHaveBeenCalledWith(0.4);
  // Any news gives it more time.
  await vi.advanceTimersByTimeAsync(9_000);
  expect(first().terminate).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(2_000);
  expect(first().terminate).toHaveBeenCalled();
  expect(PretendWorker.all).toHaveLength(2);
  await vi.advanceTimersByTimeAsync(11_000);
  expect(await result).toBe('no news from the worker');
});

it('knows within seconds that a worker is gone', async () => {
  const { load } = await import('@/three/reader');
  void load(SOURCE);
  first().say({ result: object() });
  const second = load(OTHER);
  await vi.advanceTimersByTimeAsync(3_500);
  expect(PretendWorker.all).toHaveLength(2);
  PretendWorker.all[1]?.say({ result: object() });
  expect(await second).toEqual(object());
});

it('waits for its turn, as long as the worker works for someone else', async () => {
  const { compare } = await import('@/three/reader');
  const [before, tell] = [vi.fn(), vi.fn()];
  void compare(SOURCE, OTHER, before);
  const id = first().asked[0]?.id;
  // Someone chose another version meanwhile.
  const next = compare(SOURCE, { ...OTHER, url: '/3' }, tell);
  for (let at = 1; at <= 5; at += 1) {
    await vi.advanceTimersByTimeAsync(8_000);
    first().say({ id, share: at / 10 });
  }
  expect(first().terminate).not.toHaveBeenCalled();
  expect(before).toHaveBeenCalledTimes(5);
  // The share of another question is not its own.
  expect(tell).not.toHaveBeenCalled();
  first().say({ result: object() });
  expect(await next).toEqual(object());
});

it('tells what the server refused from what this device could not do', async () => {
  const { load } = await import('@/three/reader');
  const { Refused } = await import('@/three/refused');
  const lost = load(SOURCE).catch((cause: unknown) => cause);
  first().say({ error: 'Error: answer 404 file_missing', refused: ['/1', 404, 'file_missing'] });
  const refused = await lost;
  expect(refused).toBeInstanceOf(Refused);
  expect(refused).toMatchObject({ url: '/1', status: 404, code: 'file_missing', message: 'answer 404 file_missing' });
  // Asking again at once would change nothing.
  expect(PretendWorker.all).toHaveLength(1);
});

it('does not count the time spent in the background', async () => {
  const { load } = await import('@/three/reader');
  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
  const result = load(SOURCE);
  await vi.advanceTimersByTimeAsync(60_000);
  hidden.mockReturnValue(false);
  document.dispatchEvent(new Event('visibilitychange'));
  await vi.advanceTimersByTimeAsync(9_000);
  first().say({ result: object() });
  expect(await result).toEqual(object());
  expect(PretendWorker.all).toHaveLength(1);
});

it('starts another worker after a failure', async () => {
  const { load } = await import('@/three/reader');
  const result = load(SOURCE);
  first().dispatchEvent(new Event('error'));
  await vi.advanceTimersByTimeAsync(0);
  PretendWorker.all[1]?.say({ result: object() });
  expect(await result).toEqual(object());
});

it('keeps the objects shown a moment ago, as long as they fit', async () => {
  const { load } = await import('@/three/reader');
  const show = async (url: string, size: number) => {
    const result = load({ url, format: 'stl' });
    first().say({ result: object(size) });
    return result;
  };
  await show('/1', 150);
  await show('/2', 150);
  expect(first().asked).toHaveLength(2);
  // Neither the network nor the worker has anything to do.
  expect(await load(SOURCE)).toEqual(object(150));
  expect(first().asked).toHaveLength(2);
  // One too many: the one that was not seen for the longest time goes.
  await show('/3', 150);
  await load(SOURCE);
  expect(first().asked).toHaveLength(3);
  await show('/2', 1);
  expect(first().asked).toHaveLength(4);
  // Larger than all the room: it is on screen all the same.
  await show('/4', 900);
  await load({ url: '/4', format: 'stl' });
  expect(first().asked).toHaveLength(5);
});

it('forgets the object that nobody waits for any more', async () => {
  const { load } = await import('@/three/reader');
  const old = load(SOURCE).catch((cause: Error) => cause.message);
  const plate = load({ ...SOURCE, plate: 2 }).catch((cause: Error) => cause.message);
  // Another plate of the same file goes on with what is there.
  expect(first().terminate).not.toHaveBeenCalled();
  const next = load(OTHER);
  expect(first().terminate).toHaveBeenCalled();
  expect(await old).toBe('something else is asked for');
  expect(await plate).toBe('something else is asked for');
  expect(PretendWorker.all).toHaveLength(2);
  PretendWorker.all[1]?.say({ result: object() });
  expect(await next).toEqual(object());
});

it('makes light copies without keeping the objects', async () => {
  const { load, prepare } = await import('@/three/reader');
  const copy = prepare(SOURCE);
  first().say({ result: { ...object(), light: new Uint8Array([1]) } });
  expect(await copy).toEqual(new Uint8Array([1]));
  void load(SOURCE);
  expect(first().asked).toHaveLength(2);
});
