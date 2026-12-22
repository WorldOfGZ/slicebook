import type { Page } from '@playwright/test';

import { HERE } from './instance';
import type { Album } from './picture';

const VERSIONS = [
  ['Version 1', 'First draft.'],
  ['Version 2', 'Taller wall, one rib.'],
  ['Version 3', 'Two side ribs.'],
] as const;

/** How a drawing of 800 x 600 is placed: its size, and where the object is in it. */
const SCALE = 0.33;
const [LEFT, BOTTOM] = [43, 546];
const [START, STEP] = [320, 168];

const STYLE = `
  .banner { position: relative; width: 830px; height: 280px; overflow: hidden; background: var(--surface-page); color: var(--text); font-family: var(--font); }
  .banner .foot { position: absolute; inset: auto 0 0 0; height: 59px; background: var(--surface-raised); }
  .banner h1 { position: absolute; left: 38px; top: 75px; margin: 0; font-size: 48px; line-height: 1; font-weight: var(--weight-title); font-stretch: var(--stretch-display); letter-spacing: var(--tracking-display); }
  .banner p { position: absolute; left: 39px; top: 136px; width: 224px; margin: 0; font-size: 16px; line-height: 1.4; color: var(--text-muted); }
  .banner img { position: absolute; width: ${800 * SCALE}px; top: ${280 - 59 - 13 - BOTTOM * SCALE}px; }
  .banner div.version { position: absolute; bottom: 0; width: ${STEP - 23}px; height: 59px; padding-top: 9px; box-sizing: border-box; border-top: 3px solid transparent; font-size: 12.5px; line-height: 1.3; }
  .banner div.version:last-child { border-color: var(--action); }
  .banner strong { display: block; font-weight: var(--weight-strong); }
  .banner span { color: var(--text-muted); }
`;

/** The top of the README: the name, and three versions of the same object as Slicebook draws them. */
export async function takeBanner(album: Album, page: Page, address: string, picture: (number: number) => string): Promise<void> {
  // The fonts and the colours are those of the application.
  const [, sheet = ''] = /href="([^"]+\/index-[^"]+\.css)"/.exec(await (await fetch(`${HERE}/`)).text()) ?? [];
  const versions = VERSIONS.map(
    ([title, words], at) =>
      `<div class="version" style="left: ${START + at * STEP}px"><strong>${title}</strong><span>${words}</span></div>`,
  );
  const objects = VERSIONS.map((_, at) => `<img src="${picture(at + 1)}" style="left: ${START + at * STEP - LEFT * SCALE}px" alt="">`);
  const body = `<!doctype html><link rel="stylesheet" href="${sheet}"><style>${STYLE}</style>
    <div class="banner"><div class="foot"></div>${objects.join('')}
    <h1>slicebook</h1><p>Your 3D printing projects, and every version of them.</p>${versions.join('')}</div>`;
  await page.route(`${address}/banner`, (route) => route.fulfill({ contentType: 'text/html', body }));
  for (const theme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: theme });
    await page.goto(`${address}/banner`);
    const clip = { x: 0, y: 0, width: 830, height: 280 };
    await album.take(page, theme === 'dark' ? 'banner-dark' : 'banner', clip);
  }
}
