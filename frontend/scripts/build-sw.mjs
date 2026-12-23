// Writes dist/app/sw.js after the build of the interface, from offline/sw.js: the offline page is only
// complete with every script, style, font and language that it is made of, whose names change.

import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = (name) => fileURLToPath(new URL(name, import.meta.url));
const DIST = here('../dist/app');
const PAGE = 'offline.html';
/** What cannot name another file. */
const LEAF = /\.(svg|woff2|webp|png)$/;

const all = readdirSync(DIST, { recursive: true })
  .map((name) => name.replaceAll(path.sep, '/'))
  .filter((name) => path.extname(name) && name !== 'index.html');
const read = (name) => readFileSync(path.join(DIST, name));

// A set that grows while it is read: each file brings those that it names.
const files = new Set([PAGE]);
for (const name of files) {
  if (LEAF.test(name)) continue;
  const text = read(name).toString('utf-8');
  for (const other of all) if (text.includes(path.posix.basename(other))) files.add(other);
}

const hash = createHash('sha256').update(read(PAGE));
for (const name of files) hash.update(name).update(read(name));
const list = [...files].sort().map((name) => `/${name}`);
const heading = `const CACHE = 'slicebook-${hash.digest('hex').slice(0, 12)}';\nconst FILES = ${JSON.stringify(list, null, 2)};\n`;
writeFileSync(path.join(DIST, 'sw.js'), heading + readFileSync(here('../offline/sw.js'), 'utf-8'));

const size = list.reduce((sum, name) => sum + read(name).length, 0);
process.stdout.write(`Offline page: ${list.length} files, ${Math.round(size / 1024)} KB\n`);
