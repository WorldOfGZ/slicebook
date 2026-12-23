// Draws the icons of the installed application from public/favicon.svg, into public/icons. To run again
// only when the icon changes: node scripts/draw-icons.mjs, with the browser of e2e/ installed.
import { mkdirSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const here = (path) => fileURLToPath(new URL(path, import.meta.url));
const { chromium } = createRequire(here('../../e2e/package.json'))('@playwright/test');

const icon = readFileSync(here('../public/favicon.svg'), 'utf-8');
const square = icon.replace(/ rx="\d+"/, '');
/** Android cuts what is out of a circle of 80 %: the bars get closer to the middle. */
const inside = square.replace('<path ', '<path transform="translate(16 16) scale(.85) translate(-16 -16)" ');
const ICONS = [
  ['icon-192', 192, icon],
  ['icon-512', 512, icon],
  ['maskable-512', 512, inside],
  // An iPhone rounds the corners itself, and shows black through a hole.
  ['apple-180', 180, square],
];

mkdirSync(here('../public/icons'), { recursive: true });
const browser = await chromium.launch();
for (const [name, size, svg] of ICONS) {
  const page = await browser.newPage({ viewport: { width: size, height: size } });
  await page.setContent(`<style>body{margin:0}svg{display:block;width:100vw;height:100vh}</style>${svg}`);
  await page.screenshot({ path: here(`../public/icons/${name}.png`), omitBackground: true });
}
await browser.close();
