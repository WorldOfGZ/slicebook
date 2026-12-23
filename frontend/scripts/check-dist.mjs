// Check the two production builds, after `npm run build`:
//  - nothing is loaded from another site, and no page contains an inline script or style, which
//    the content security policy would block,
//  - the icons of the installed application are there,
//  - the public share page only refers to addresses under /s/ (docs/adr/0008).

import { existsSync, readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const DIST = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../dist');
const problems = [];

function filesOf(build, extension) {
  return readdirSync(path.join(DIST, build), { recursive: true })
    .filter((name) => name.endsWith(extension))
    .map((name) => path.join(DIST, build, name));
}

function report(file, message) {
  problems.push(`${path.relative(DIST, file)}: ${message}`);
}

for (const build of ['app', 'share']) {
  for (const file of filesOf(build, '.html')) {
    const html = readFileSync(file, 'utf-8');
    if (/<script(?![^>]*\ssrc=)/.test(html)) report(file, 'inline script');
    if (/<style|\sstyle=/.test(html)) report(file, 'inline style');
    for (const [, url] of html.matchAll(/(?:src|href)="([^"]+)"/g)) {
      if (/^(?:https?:)?\/\//.test(url)) report(file, `loads another site: ${url}`);
      else if (build === 'share' && !url.startsWith('/s/')) report(file, `leaves /s/: ${url}`);
    }
  }
  for (const file of filesOf(build, '.css')) {
    for (const [, url] of readFileSync(file, 'utf-8').matchAll(/url\(["']?([^"')]+)/g)) {
      if (url.startsWith('data:')) continue;
      if (/^(?:https?:)?\/\//.test(url)) report(file, `loads another site: ${url}`);
      else if (build === 'share' && url.startsWith('/') && !url.startsWith('/s/')) {
        report(file, `leaves /s/: ${url}`);
      }
    }
  }
}
for (const file of filesOf('share', '.js')) {
  if (/["'`]\/(?:assets|api)\//.test(readFileSync(file, 'utf-8'))) report(file, 'leaves /s/');
}

const manifest = path.join(DIST, 'app/manifest.webmanifest');
for (const { src } of JSON.parse(readFileSync(manifest, 'utf-8')).icons) {
  if (!existsSync(path.join(DIST, 'app', src))) report(manifest, `no such icon: ${src}`);
}

if (problems.length > 0) {
  process.stderr.write(`Build check failed:\n${problems.map((line) => `  ${line}\n`).join('')}`);
  process.exit(1);
}
process.stdout.write('Build check passed: no third party, share page confined to /s/\n');
