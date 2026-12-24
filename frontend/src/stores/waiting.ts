import { defineStore } from 'pinia';
import { ref, shallowRef, watch } from 'vue';

import { api, ApiFailure, connection, type ErrorCode, unwrap, type WaitingFile } from '@/api/client';
import { patiently, sendFile } from '@/api/upload';
import { useLeaving } from '@/leaving';

import { useSession } from './session';

/** A file that did not arrive, and why. It stays in the memory of the page, to be sent again. */
export interface Lost {
  file: File;
  code: ErrorCode;
}

/** What sending again changes nothing to. */
const FINAL: ErrorCode[] = ['wrong_content', 'too_large', 'forbidden'];
export const canSendAgain = ({ code }: Lost) => !FINAL.includes(code);

/**
 * The files that have no project yet (docs/adr/0034). Here rather than in the home page: they go on
 * arriving while someone looks at something else.
 */
export const useWaiting = defineStore('waiting', () => {
  const files = ref<WaitingFile[]>([]);
  /** How many are on their way, and how far all of them are, from 0 to 1. */
  const sending = ref(0);
  const share = ref(0);
  const lost = shallowRef<Lost[]>([]);
  const busy = ref(false);
  useLeaving(busy);

  let asked = 0;
  /** A failure says nothing: the rest of the page matters more. */
  async function load(): Promise<void> {
    asked += 1;
    const turn = asked;
    try {
      const found = await unwrap(api.GET('/api/v1/waiting'));
      // One may have been sorted meanwhile.
      if (turn === asked) files.value = found;
    } catch {
      // The next time.
    }
  }

  function put(file: WaitingFile): void {
    asked += 1;
    files.value = files.value.map((one) => (one.id === file.id ? file : one));
  }
  function forget({ id }: WaitingFile): void {
    asked += 1;
    files.value = files.value.filter((one) => one.id !== id);
  }

  const queue: File[] = [];
  let total = 0;
  let sent = 0;
  let stopping = new AbortController();

  async function sendOne(file: File, signal: AbortSignal): Promise<void> {
    const upload_id = await sendFile(undefined, file, (part) => (share.value = (sent + part * file.size) / total), signal);
    const body = { upload_id, name: file.name };
    await patiently(() => unwrap(api.POST('/api/v1/waiting', { body, signal })), signal);
    await load();
  }

  /** One after the other. One that is refused does not stop the next, and more can come meanwhile. */
  async function send(more: File[]): Promise<void> {
    lost.value = [];
    queue.push(...more);
    total += more.reduce((sum, { size }) => sum + size, 0);
    sending.value = queue.length + Number(busy.value);
    if (busy.value || !queue.length) return;
    busy.value = true;
    stopping = new AbortController();
    const { signal } = stopping;
    share.value = sent = 0;
    for (let file = queue.shift(); file; file = queue.shift()) {
      sending.value = queue.length + 1;
      try {
        await sendOne(file, signal);
      } catch (problem) {
        if (signal.aborted) break;
        const code = problem instanceof ApiFailure ? problem.code : 'internal';
        if (code === 'internal') connection.onProblem?.(problem);
        lost.value = [...lost.value, { file, code }];
      }
      sent += file.size;
    }
    queue.length = sending.value = total = 0;
    busy.value = false;
  }

  /** What arrived stays. */
  const stop = () => stopping.abort();
  const session = useSession();
  // Whoever signs in next on this device must not see them, not even for a moment.
  watch(
    () => session.account?.id,
    () => {
      asked += 1;
      stop();
      files.value = [];
      lost.value = [];
    },
    { flush: 'sync' },
  );
  const sendAgain = () => send(lost.value.filter(canSendAgain).map(({ file }) => file));

  return { files, sending, share, lost, load, put, forget, send, stop, sendAgain };
});
