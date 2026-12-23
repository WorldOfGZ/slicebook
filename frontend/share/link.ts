import type { components } from '@/api/schema';
import { hear } from '@/fresh';

type Schemas = components['schemas'];
export type PublicView = Schemas['PublicView'];
export type PublicFile = Schemas['PublicFile'];
export type ErrorCode = Schemas['ErrorCode'] | 'network';

/** The link this page was opened with. Everything it loads is under it. */
const base = () => window.location.pathname.split('/').slice(0, 3).join('/');

/** Given for the password. Kept in memory only: nothing is stored on the visitor's device. */
let key = '';

/** An address under the link, with the key when there is one. */
export function address(path: string, query: Record<string, string> = {}): string {
  const all = new URLSearchParams({ ...query, ...(key && { key }) }).toString();
  return `${base()}/${path}${all && `?${all}`}`;
}

export class Refused extends Error {
  constructor(readonly code: ErrorCode) {
    super(code);
  }
}

async function ask<T>(path: string, options?: RequestInit): Promise<T> {
  let answer: Response;
  try {
    answer = await fetch(address(path), options);
  } catch {
    throw new Refused('network');
  }
  hear(answer);
  if (answer.ok) return (await answer.json()) as T;
  const { code } = (await answer.json().catch(() => ({}))) as { code?: ErrorCode };
  throw new Refused(code ?? (answer.status === 404 ? 'not_found' : 'network'));
}

export const open = () => ask<PublicView>('data');

export async function unlock(password: string): Promise<void> {
  const answer = await ask<Schemas['Key']>('unlock', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password }),
  });
  ({ key } = answer);
}
