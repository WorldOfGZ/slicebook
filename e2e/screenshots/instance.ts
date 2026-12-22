import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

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
  // The image comes from the code that is here: nothing to build when nothing changed. CI has just made it.
  if (!process.env.CI) docker('build', '--quiet', '--tag', IMAGE, '--build-arg', 'DEV_UI=1', '.');
  stop();
  docker('run', '--detach', '--name', CONTAINER, '--publish', `127.0.0.1:${PORT}:8020`, '--env', 'APP_VERSION=1.0.0', IMAGE);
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
