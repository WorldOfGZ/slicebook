// Draws the spools of the filament page, into src/assets/spools. To run again only when the light of
// objects changes (src/three/stage.ts): node scripts/draw-spools.mjs, with Chrome installed. With
// "frame", only where the filament is in them.
import { mkdirSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';

const here = (path) => fileURLToPath(new URL(path, import.meta.url));
const { chromium } = createRequire(here('../../e2e/package.json'))('@playwright/test');
const LEVELS = 10;

const server = await createServer({
  configFile: false,
  root: here('..'),
  resolve: { alias: { '@': here('../src') } },
  server: { port: 5199, strictPort: true, host: '127.0.0.1' },
});
await server.listen();
const browser = await chromium.launch({ channel: 'chrome' });
try {
  const page = await browser.newPage();
  page.on('pageerror', (error) => console.error(error.message));
  await page.goto('http://127.0.0.1:5199/scripts/spools/index.html');
  await page.waitForFunction('window.draw', undefined, { timeout: 60_000 });
  mkdirSync(here('../src/assets/spools'), { recursive: true });
  writeFileSync(here('../src/assets/spools/frame.json'), `${JSON.stringify(await page.evaluate(() => window.frame()), null, 2)}\n`);
  for (let level = 0; level <= LEVELS && process.argv[2] !== 'frame'; level += 1) {
    const drawn = await page.evaluate((share) => window.draw(share), level / LEVELS);
    for (const [name, content] of Object.entries(drawn)) {
      if (name === 'light' && !level) continue;
      writeFileSync(here(`../src/assets/spools/${name}-${level}.webp`), Buffer.from(content, 'base64'));
    }
    console.log(`${level} / ${LEVELS}`);
  }
} finally {
  await browser.close();
  await server.close();
}
