import type { App } from 'vue';

import { api, ApiFailure, connection } from '@/api/client';
import { isAsking } from '@/fresh';

/**
 * What goes wrong in the browser goes to the logs of its own server, and nowhere else
 * (docs/adr/0024): nobody but its user would see it. The server leaves out what messages quote.
 */
export type Seriousness = 'error' | 'warning';

/** Once a page fails, it can fail in a loop. */
const MOST = 20;
const told = new Set<string>();
let kindOfPage = () => '';

/** Those of the browser itself are not always of the same family. */
const isError = (problem: unknown): problem is Error =>
  typeof problem === 'object' && problem !== null && 'name' in problem && 'message' in problem;

/** Tell the server, once for each problem. Nothing is said to the person here, nor waited for. */
export function tell(problem: unknown, level: Seriousness = 'error'): void {
  // The server already knows what it refused. A stranger cannot write there.
  if (isAsking(problem) || problem instanceof ApiFailure || !connection.csrfToken || told.size >= MOST) return;
  const { name, message, stack = '' } = isError(problem) ? problem : new Error(String(problem));
  // Someone went elsewhere before the answer came.
  if (name === 'AbortError' || told.has(name + message)) return;
  told.add(name + message);
  const body = {
    level,
    name: /^\w{1,60}$/.test(name) ? name : 'Error',
    reason: message.slice(0, 2000),
    stack: stack.slice(0, 20_000),
    page: kindOfPage(),
  };
  void api.POST('/api/v1/logs', { body }).catch(() => undefined);
}

/** Listen to everything that nobody expected. `page` gives the kind of page, and not which one. */
export function watchProblems(app: App, page: () => string): void {
  kindOfPage = page;
  connection.onProblem = tell;
  app.config.errorHandler = (problem) => {
    if (isAsking(problem)) return;
    tell(problem);
    // As without this handler, for whoever has the tools of the browser open.
    globalThis.reportError(problem);
  };
  // Without an error, it is a remark of the browser, or a script that is not ours.
  window.addEventListener('error', ({ error }) => error && tell(error));
  window.addEventListener('unhandledrejection', (event) => {
    if (isAsking(event.reason)) event.preventDefault();
    else tell(event.reason);
  });
}

/** Forget what was told, for the tests. */
export const forgetProblems = () => told.clear();
