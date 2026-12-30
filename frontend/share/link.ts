import type { components } from '@/api/schema';
import { drop, follow } from '@/browser';
import { hear } from '@/fresh';

type Schemas = components['schemas'];
export type PublicView = Schemas['PublicView'];
export type PublicFile = Schemas['PublicFile'];
export type ErrorCode = Schemas['ErrorCode'] | 'network';

/** The link this page was opened with. Everything it loads is under it. */
const base = () => window.location.pathname.split('/').slice(0, 3).join('/');

/**
 * Given for the password. Kept in memory only: nothing is stored on the visitor's device. It opens
 * the whole link, so it is in no address either, which the browser would write in its history.
 */
let pageKey = '';

/** An address under the link, with the key of what it leads to when there is one. */
export function address(path: string, key: string | null = null, query: Record<string, string> = {}): string {
  const all = new URLSearchParams({ ...query, ...(key && { key }) }).toString();
  return `${base()}/${path}${all && `?${all}`}`;
}

export class Refused extends Error {
  constructor(readonly code: ErrorCode) {
    super(code);
  }
}

async function reach(where: string, options?: RequestInit): Promise<Response> {
  let answer: Response;
  try {
    answer = await fetch(where, options);
  } catch {
    throw new Refused('network');
  }
  hear(answer);
  if (answer.ok) return answer;
  const { code } = (await answer.json().catch(() => ({}))) as { code?: ErrorCode };
  throw new Refused(code ?? (answer.status === 404 ? 'not_found' : 'network'));
}

const ask = async <T>(path: string, options?: RequestInit) =>
  (await (await reach(address(path), options)).json()) as T;

/**
 * Download something, once the server said that it can be had: some browsers keep an error as if it
 * were the file. The question does not count as a download, and one byte answers it.
 */
export async function download(path: string, key: string | null): Promise<void> {
  const answer = await reach(address(path, key, { view: '1' }), { headers: { Range: 'bytes=0-0' } });
  drop(answer.body);
  follow(address(path, key));
}

export const open = () => ask<PublicView>('data', pageKey ? { headers: { 'X-Share-Key': pageKey } } : undefined);

export async function unlock(password: string): Promise<void> {
  const answer = await ask<Schemas['Key']>('unlock', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password }),
  });
  pageKey = answer.key;
}
