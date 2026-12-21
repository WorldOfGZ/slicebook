import createClient from 'openapi-fetch';

import type { components, paths } from './schema';

type Schemas = components['schemas'];
export type Account = Schemas['Account'];
export type Activity = Schemas['Activity'];
export type InstanceSettings = Schemas['InstanceSettings'];
export type Link = Schemas['Link'];
export type Role = Schemas['Role'];
export type Scope = Schemas['Scope'];
export type SessionState = Schemas['SessionState'];
export type Token = Schemas['Token'];
export type TwoStepSecret = Schemas['TwoStepSecret'];

/** Codes the server returns, plus "network" when it does not answer at all. */
export type ErrorCode = Schemas['ErrorCode'] | 'network';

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

/** Set by the session store: the proof sent with every change, and what to do when signed out. */
export const connection: { csrfToken?: string; onSignedOut?: () => void } = {};

api.use({
  onRequest({ request }) {
    if (connection.csrfToken && request.method !== 'GET') {
      request.headers.set('X-CSRF-Token', connection.csrfToken);
    }
    return request;
  },
});

type Reply<T> = { data?: T; error?: unknown; response: Response };

/** Return the data of a request, or throw an ApiFailure. */
export async function unwrap<T>(request: Promise<Reply<T>>): Promise<T> {
  let reply: Reply<T>;
  try {
    reply = await request;
  } catch (cause) {
    throw new ApiFailure('network', String(cause));
  }
  if (reply.response.ok) return reply.data as T;
  const { code, message } = (reply.error ?? {}) as Partial<Schemas['ApiError']>;
  if (code === 'signed_out') connection.onSignedOut?.();
  // A proxy in front of the server may answer with a page of its own.
  throw new ApiFailure(code ?? 'network', message ?? 'Unexpected answer');
}
