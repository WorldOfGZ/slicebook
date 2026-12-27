import type { Page } from '@playwright/test';

import { IMPORTS, serve } from '../video/stand';
import { sheetOfTokens } from './instance';
import type { Album } from './picture';

/** Where things stand, in pixels. */
interface Layout {
  width: number;
  height: number;
  left: number;
  title: number;
  words: { width: number; size: number };
  /** How the object is seen: see draw() in e2e/video/object.js. */
  scene: object;
}
/** The top of the README. */
const BANNER: Layout = {
  width: 830, height: 388, left: 44, title: 62, words: { width: 320, size: 23 },
  scene: { aside: 0.2, near: 0.8, middle: [0, 0, 49], tall: 0.62, turn: -4, apart: 1 },
};
/** What a link to the repository shows in a message. GitHub wants 1280 x 640. */
const CARD: Layout = {
  width: 640, height: 320, left: 38, title: 50, words: { width: 270, size: 20 },
  scene: { aside: 0.22, near: 0.8, middle: [0, 0, 49], tall: 0.62, turn: -4, apart: 1 },
};
/** Pixels of the drawing for each one of the page. */
const SHARP = 2;

function body({ width, height, left, title, words }: Layout, sheet: string): string {
  // The fonts and the colours are those of the application.
  return `<!doctype html><link rel="stylesheet" href="${sheet}">${IMPORTS}<style>
    .banner { position: relative; box-sizing: border-box; width: ${width}px; height: ${height}px; padding-left: ${left}px; overflow: hidden; display: flex; flex-direction: column; justify-content: center; gap: 14px; background: var(--surface-page); color: var(--text); font-family: var(--font); }
    canvas { position: absolute; inset: 0; width: 100%; height: 100%; }
    h1, p { position: relative; margin: 0; }
    h1 { font-size: ${title}px; line-height: 1; font-weight: var(--weight-title); font-stretch: var(--stretch-display); letter-spacing: var(--tracking-display); }
    p { width: ${words.width}px; font-size: ${words.size}px; line-height: 1.3; text-wrap: balance; }
    </style><div class="banner"><canvas width="${width * SHARP}" height="${height * SHARP}"></canvas>
    <h1>slicebook</h1><p>Your 3D printing projects, organized, on track and ready to make again.</p></div>`;
}

/** The name, and an object with all it takes, as Slicebook draws it. */
export async function takeBanners(album: Album, page: Page, address: string): Promise<void> {
  const sheet = await sheetOfTokens();
  await serve(page, address);
  const show = async (name: string, layout: Layout, colorScheme: 'light' | 'dark') => {
    await page.route(`${address}/${name}`, (route) => route.fulfill({ contentType: 'text/html', body: body(layout, sheet) }));
    await page.emulateMedia({ colorScheme });
    await page.goto(`${address}/${name}`);
    await page.evaluate(
      async ({ scene, dark }) => {
        const { open } = (await import('/film/object.js' as string)) as { open: (...all: unknown[]) => Promise<(scene: object) => void> };
        (await open(document.querySelector('canvas'), '/film/', undefined, { dark }))(scene);
      },
      { scene: layout.scene, dark: colorScheme === 'dark' },
    );
    return { x: 0, y: 0, width: layout.width, height: layout.height };
  };
  await album.take(page, 'banner', await show('banner', BANNER, 'light'));
  await album.take(page, 'banner-dark', await show('banner-dark', BANNER, 'dark'));
  // To send by hand, in the settings of the repository: docs/dev/release.md
  await album.takePng(page, '.github/social-preview.png', await show('card', CARD, 'light'));
}
