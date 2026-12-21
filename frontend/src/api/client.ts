import createClient from 'openapi-fetch';

import type { components, paths } from './schema';

/** Codes the server returns, plus "network" when it does not answer at all. */
export type ErrorCode = components['schemas']['ErrorCode'] | 'network';

/** A failed request. Show `errors.<code>` to the user; the message is for developers. */
export class ApiFailure extends Error {
  constructor(
    readonly code: ErrorCode,
    message: string,
  ) {
    super(message);
    this.name = 'ApiFailure';
  }
}

// The types come from docs/openapi.json: `npm run api:types`.
export const api = createClient<paths>({
  baseUrl: globalThis.location.origin,
  // Resolved at call time, so that tests can replace it.
  fetch: (request) => globalThis.fetch(request),
});

type Reply<T> = { data?: T; error?: unknown };

/** Return the data of a request, or throw an ApiFailure. */
export async function unwrap<T>(request: Promise<Reply<T>>): Promise<T> {
  let reply: Reply<T>;
  try {
    reply = await request;
  } catch (cause) {
    throw new ApiFailure('network', String(cause));
  }
  if (reply.data !== undefined) return reply.data;
  const { code, message } = (reply.error ?? {}) as Partial<components['schemas']['ApiError']>;
  // A proxy in front of the server may answer with a page of its own.
  throw new ApiFailure(code ?? 'network', message ?? 'Unexpected answer');
}
