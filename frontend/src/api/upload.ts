import { api, ApiFailure, unwrap } from './client';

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

/**
 * Send a file in pieces and return the identifier of the upload. The pieces get smaller when a
 * proxy refuses them, so nobody has to know its limit.
 */
export async function sendFile(
  projectId: string,
  content: Blob,
  onProgress: (share: number) => void = () => undefined,
  signal?: AbortSignal,
): Promise<string> {
  const project = { project_id: projectId };
  const upload = await unwrap(
    api.POST('/api/v1/projects/{project_id}/uploads', {
      params: { path: project },
      body: { size: content.size },
      signal,
    }),
  );
  const path = { ...project, upload_id: upload.id };
  let { received } = upload;
  let size = FIRST_PIECE;
  try {
    while (received < content.size) {
      const piece = content.slice(received, received + size);
      try {
        const state = await patiently(
          () =>
            unwrap(
              api.PUT('/api/v1/projects/{project_id}/uploads/{upload_id}', {
                params: { path, query: { offset: received } },
                // Described as text by the API, sent as it is.
                body: piece as unknown as string,
                bodySerializer: (body) => body as unknown as Blob,
                headers: { 'Content-Type': 'application/octet-stream' },
                signal,
              }),
            ),
          signal,
        );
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
    if (signal?.aborted) {
      const cancel = api.DELETE('/api/v1/projects/{project_id}/uploads/{upload_id}', {
        params: { path },
      });
      await unwrap(cancel).catch(() => undefined);
    }
    throw cause;
  }
  return upload.id;
}
