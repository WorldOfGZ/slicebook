import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { type BrowserContext, expect, type Page } from '@playwright/test';

/** The throwaway instance that is photographed, filled with the examples of the documentation. */
export const CONTAINER = 'slicebook-screenshots';
const IMAGE = 'slicebook:e2e';
const PORT = 8024;
export const HERE = `http://localhost:${PORT}`;
export const ROOT = fileURLToPath(new URL('../..', import.meta.url));
export const OWNER = { username: 'alex', password: 'three quiet otters' };

export const docker = (...options: string[]) =>
  execFileSync('docker', options, { encoding: 'utf8', cwd: ROOT, stdio: ['ignore', 'pipe', 'pipe'] }).trim();
export const inside = (...command: string[]) => docker('exec', '-u', '1000:1000', CONTAINER, ...command);

/** The examples hold no movements, to stay small. These have the size that people know. */
const FILL = `
from pathlib import Path
for path in Path("/library/_import").glob("*/*.gcode/*"):
    start, mark, end = path.read_text().partition("; An example")
    moves = (f"G1 X{i * 37 % 1800 / 10} Y{i * 53 % 1600 / 10} E{i % 90 / 1000:.5f}" for i in range(180_000))
    path.write_text("\\n".join((start, *moves, mark + end)))
`;

export default async function start(): Promise<() => void> {
  // AGAIN=1 goes on with the one that KEEP=1 left.
  if (process.env.AGAIN) return () => undefined;
  // The image comes from the code that is here: nothing to build when nothing changed. CI has just made it.
  if (!process.env.CI) docker('build', '--quiet', '--tag', IMAGE, '--build-arg', 'DEV_UI=1', '.');
  stop();
  docker('run', '--detach', '--name', CONTAINER, '--publish', `127.0.0.1:${PORT}:8020`, '--env', 'APP_VERSION=0.1.0', IMAGE);
  for (let tries = 0; ; tries += 1) {
    if (docker('inspect', '--format', '{{.State.Health.Status}}', CONTAINER) === 'healthy') break;
    if (tries > 60) throw new Error('the instance does not start');
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  docker('cp', 'docs/examples/library/.', `${CONTAINER}:/library/_import`);
  docker('exec', CONTAINER, 'python', '-c', FILL);
  // KEEP=1 leaves it running, to look around: http://localhost:8024
  return process.env.KEEP ? () => undefined : stop;
}

function stop(): void {
  docker('rm', '--force', '--volumes', CONTAINER);
}

/** Start what the integrations talk to. */
export function pretend(): void {
  const script = readFileSync(new URL('pretend.py', import.meta.url), 'utf8');
  docker('exec', '--detach', '-u', '1000:1000', CONTAINER, 'python', '-c', script);
}

/** Change what no route can: when things happened. */
export function sql(...changes: string[]): void {
  const script = 'import sqlite3, sys\nwith sqlite3.connect("/data/slicebook.db", timeout=20) as db:\n    [db.execute(one) for one in sys.argv[1:]]';
  inside('python', '-c', script, ...changes);
}

/** The API, as someone who is signed in. */
export class Api {
  cookie = '';
  private csrf = '';

  async call<T>(method: string, path: string, body?: unknown): Promise<T> {
    const answer = await fetch(`${HERE}/api/v1${path}`, {
      method,
      headers: { 'Content-Type': 'application/json', Cookie: this.cookie, 'X-CSRF-Token': this.csrf },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const text = await answer.text();
    if (!answer.ok) throw new Error(`${method} ${path}: ${answer.status} ${text}`);
    this.cookie = answer.headers.get('set-cookie')?.split(';')[0] ?? this.cookie;
    const found = (text ? JSON.parse(text) : undefined) as T & { csrf_token?: string };
    this.csrf = found?.csrf_token ?? this.csrf;
    return found;
  }
}

export interface Project {
  id: string;
  title: string;
  files: { id: string; name: string; versions: { number: number }[] }[];
}

/** Create the account of the owner, whose browser gets the session from here: otherwise, it would look closed since. */
export async function settle(api: Api, context: BrowserContext, address: string): Promise<void> {
  if ((await api.call<{ state: string }>('GET', '/session')).state === 'setup') {
    await api.call('POST', '/setup', { ...OWNER, code: inside('python', '-m', 'slicebook', 'setup-code') });
  }
  await api.call('POST', '/session', { ...OWNER, stay: true });
  const [name = '', value = ''] = api.cookie.split('=');
  await context.addCookies([{ name, value, url: address, httpOnly: true, secure: address.startsWith('https'), sameSite: 'Lax' }]);
  await api.call('PUT', '/updates', { enabled: false });
}

/** Import the examples, and have their pictures drawn: the first browser that opens an object does it. */
export async function fill(api: Api, page: Page, address: string): Promise<Map<string, Project>> {
  for (const one of await api.call<{ name: string; title: string }[]>('GET', '/imports')) {
    await api.call('POST', '/imports', { name: one.name, title: one.title, remove: false });
  }
  await expect
    .poll(async () => (await api.call<{ job: { state: string } }[]>('GET', '/imports')).map(({ job }) => job.state), { timeout: 60_000 })
    .toEqual(Array(8).fill('done'));
  const projects = new Map<string, Project>();
  for (const { id } of await api.call<{ id: string }[]>('GET', '/projects')) {
    const project = await api.call<Project>('GET', `/projects/${id}`);
    projects.set(project.title, project);
    for (const file of project.files.filter((one) => /\.(stl|3mf)$/.test(one.name))) {
      await page.goto(`${address}/projects/${id}?file=${file.id}`);
      for (const { number } of file.versions.toReversed()) {
        const drawn = page.waitForResponse((one) => one.request().method() === 'PUT' && one.url().includes(`/versions/${number}/picture`));
        if (file.versions.length > 1) await page.getByRole('list', { name: `Versions of ${file.name}` }).getByRole('button', { name: `Version ${number}` }).click();
        await drawn;
      }
    }
  }
  return projects;
}

/** The style sheet of the application that holds its fonts and colours. Its name depends on the build. */
export async function sheetOfTokens(): Promise<string> {
  const read = async (path: string) => (await fetch(HERE + path)).text();
  for (const [, sheet = ''] of (await read('/')).matchAll(/href="([^"]+\.css)"/g)) {
    if (/--surface-page:/.test(await read(sheet))) return sheet;
  }
  throw new Error('no style sheet has the colours of the application');
}
