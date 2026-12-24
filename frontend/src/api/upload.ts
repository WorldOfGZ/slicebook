import { api, ApiFailure, type UploadState, unwrap } from './client';
import { plain } from './plain';

const MB = 1024 * 1024;
const FIRST_PIECE = 8 * MB;
const SMALLEST_PIECE = MB / 4;
/** With the wait doubling each time, about a minute: a phone changing networks, a restart. */
const TRIES = 6;

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Ask again when nothing says that the server refused. Every request here can be repeated. */
export async function patiently<T>(request: () => Promise<T>, signal?: AbortSignal): Promise<T> {
  for (let tries = 1; ; tries += 1) {
    try {
      return await request();
    } catch (cause) {
      const again =
        cause instanceof ApiFailure && ['network', 'too_many_attempts'].includes(cause.code);
      if (!again || tries === TRIES || signal?.aborted) throw cause;
      await pause(1000 * 2 ** (tries - 1));
    }
  }
}

/** Where a file goes: the same three requests, for a project or for what has none yet. */
interface Way {
  start: (size: number, signal?: AbortSignal) => Promise<UploadState>;
  send: (upload_id: string, offset: number, piece: Blob, signal?: AbortSignal) => Promise<UploadState>;
  cancel: (upload_id: string) => Promise<unknown>;
}

const toProject = (project_id: string): Way => ({
  start: (size, signal) =>
    unwrap(api.POST('/api/v1/projects/{project_id}/uploads', { params: { path: { project_id } }, body: { size }, signal })),
  send: (upload_id, offset, piece, signal) =>
    unwrap(
      api.PUT('/api/v1/projects/{project_id}/uploads/{upload_id}', {
        params: { path: { project_id, upload_id }, query: { offset } }, ...plain(piece), signal,
      }),
    ),
  cancel: (upload_id) =>
    unwrap(api.DELETE('/api/v1/projects/{project_id}/uploads/{upload_id}', { params: { path: { project_id, upload_id } } })),
});

const toWait: Way = {
  start: (size, signal) => unwrap(api.POST('/api/v1/waiting/uploads', { body: { size }, signal })),
  send: (upload_id, offset, piece, signal) =>
    unwrap(
      api.PUT('/api/v1/waiting/uploads/{upload_id}', {
        params: { path: { upload_id }, query: { offset } }, ...plain(piece), signal,
      }),
    ),
  cancel: (upload_id) =>
    unwrap(api.DELETE('/api/v1/waiting/uploads/{upload_id}', { params: { path: { upload_id } } })),
};

/**
 * Send a file in pieces and return the identifier of the upload. The pieces get smaller when a
 * proxy refuses them, so nobody has to know its limit. Without a project, the file will wait for one.
 */
export async function sendFile(
  projectId: string | undefined,
  content: Blob,
  onProgress: (share: number) => void = () => undefined,
  signal?: AbortSignal,
): Promise<string> {
  const way = projectId === undefined ? toWait : toProject(projectId);
  const upload = await way.start(content.size, signal);
  let { received } = upload;
  let size = FIRST_PIECE;
  try {
    while (received < content.size) {
      const piece = content.slice(received, received + size);
      try {
        const state = await patiently(() => way.send(upload.id, received, piece, signal), signal);
        ({ received } = state);
        onProgress(received / content.size);
      } catch (cause) {
        const tooLarge = cause instanceof ApiFailure && cause.code === 'too_large';
        if (!tooLarge || size <= SMALLEST_PIECE) throw cause;
        size /= 2;
      }
    }
  } catch (cause) {
    // Forgotten by the server after a day anyway.
    if (signal?.aborted) await way.cancel(upload.id).catch(() => undefined);
    throw cause;
  }
  return upload.id;
}
