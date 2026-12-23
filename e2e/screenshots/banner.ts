import type { Page } from '@playwright/test';

import { HERE } from './instance';
import type { Album } from './picture';

const VERSIONS = [
  ['Version 1', 'First draft.'],
  ['Version 2', 'Taller wall, one rib.'],
  ['Version 3', 'Two side ribs.'],
] as const;

/** Where the object is in a drawing of 800 x 600. */
const [LEFT, BOTTOM] = [43, 546];

/** Where things stand, in pixels. */
interface Layout {
  width: number;
  height: number;
  /** The band of the versions. */
  foot: number;
  /** Size of the drawings, place of the first object, and distance to the next one. */
  scale: number;
  start: number;
  step: number;
  title: { left: number; top: number; size: number };
  words: { top: number; width: number; size: number };
}
/** The top of the README. */
const BANNER: Layout = {
  width: 830, height: 280, foot: 59, scale: 0.33, start: 320, step: 168,
  title: { left: 38, top: 75, size: 48 }, words: { top: 136, width: 224, size: 16 },
};
/** What a link to the repository shows in a message. GitHub wants 1280 x 640. */
const CARD: Layout = {
  width: 640, height: 320, foot: 59, scale: 0.27, start: 40, step: 196,
  title: { left: 38, top: 26, size: 46 }, words: { top: 79, width: 560, size: 17 },
};

function draw(layout: Layout, sheet: string, picture: (number: number) => string): string {
  const { width, height, foot, scale, start, step, title, words } = layout;
  const left = (at: number) => start + at * step;
  const objects = VERSIONS.map((_, at) => `<img src="${picture(at + 1)}" style="left: ${left(at) - LEFT * scale}px" alt="">`);
  const versions = VERSIONS.map(
    ([name, change], at) => `<div class="version" style="left: ${left(at)}px"><strong>${name}</strong><span>${change}</span></div>`,
  );
  // The fonts and the colours are those of the application.
  return `<!doctype html><link rel="stylesheet" href="${sheet}"><style>
    .banner { position: relative; width: ${width}px; height: ${height}px; overflow: hidden; background: var(--surface-page); color: var(--text); font-family: var(--font); }
    .foot { position: absolute; inset: auto 0 0 0; height: ${foot}px; background: var(--surface-raised); }
    h1 { position: absolute; left: ${title.left}px; top: ${title.top}px; margin: 0; font-size: ${title.size}px; line-height: 1; font-weight: var(--weight-title); font-stretch: var(--stretch-display); letter-spacing: var(--tracking-display); }
    p { position: absolute; left: ${title.left + 1}px; top: ${words.top}px; width: ${words.width}px; margin: 0; font-size: ${words.size}px; line-height: 1.4; color: var(--text-muted); }
    img { position: absolute; width: ${800 * scale}px; top: ${height - foot - 13 - BOTTOM * scale}px; }
    .version { position: absolute; bottom: 0; width: ${step - 23}px; height: ${foot}px; padding-top: 9px; box-sizing: border-box; border-top: 3px solid transparent; font-size: 12.5px; line-height: 1.3; }
    .version:last-child { border-color: var(--action); }
    strong { display: block; font-weight: var(--weight-strong); }
    span { color: var(--text-muted); }
    </style><div class="banner"><div class="foot"></div>${objects.join('')}
    <h1>slicebook</h1><p>Your 3D printing projects, and every version of them.</p>${versions.join('')}</div>`;
}

/** The style sheet of the application that holds its fonts and colours. Its name depends on the build. */
async function sheetOfTokens(): Promise<string> {
  const read = async (path: string) => (await fetch(HERE + path)).text();
  for (const [, sheet = ''] of (await read('/')).matchAll(/href="([^"]+\.css)"/g)) {
    if (/--surface-page:/.test(await read(sheet))) return sheet;
  }
  throw new Error('no style sheet has the colours of the application');
}

/** The name, and three versions of the same object as Slicebook draws them. */
export async function takeBanners(album: Album, page: Page, address: string, picture: (number: number) => string): Promise<void> {
  const sheet = await sheetOfTokens();
  const show = async (name: string, layout: Layout, colorScheme: 'light' | 'dark') => {
    const body = draw(layout, sheet, picture);
    await page.route(`${address}/${name}`, (route) => route.fulfill({ contentType: 'text/html', body }));
    await page.emulateMedia({ colorScheme });
    await page.goto(`${address}/${name}`);
    return { x: 0, y: 0, width: layout.width, height: layout.height };
  };
  await album.take(page, 'banner', await show('banner', BANNER, 'light'));
  await album.take(page, 'banner-dark', await show('banner-dark', BANNER, 'dark'));
  // To send by hand, in the settings of the repository: docs/dev/release.md
  await album.takePng(page, '.github/social-preview.png', await show('card', CARD, 'light'));
}
