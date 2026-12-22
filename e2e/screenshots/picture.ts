import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

import type { Browser, Page } from '@playwright/test';

import { ROOT } from './instance';

const FOLDER = join(ROOT, 'docs', 'images');
/** Below this share of points that look different, the picture that exists is as good: less than a word. */
const SAME = 0.00002;

const CORNER = 24;

interface Clip {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** What is on a page, or a part of it, once nothing moves any more. */
async function still(page: Page, name: string, clip?: Clip): Promise<Buffer> {
  await page.mouse.move(0, 0);
  await page.evaluate(async () => {
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    await document.fonts.ready;
    await Promise.all([...document.images].map((image) => image.decode().catch(() => undefined)));
  });
  // The shadows of an object get softer little by little once it stops.
  let before: Buffer | undefined;
  for (let tries = 0; tries < 20; tries += 1) {
    await page.waitForTimeout(700);
    const now = await page.screenshot({ animations: 'disabled', caret: 'hide', clip });
    if (before?.equals(now)) return now;
    before = now;
  }
  throw new Error(`${name} never stops moving`);
}

/** Writes pictures as WebP, and leaves alone those that did not change: git keeps every one. */
export class Album {
  private constructor(private readonly page: Page) {}

  static async open(browser: Browser): Promise<Album> {
    return new Album(await browser.newPage());
  }

  /** Take what is on a page, or a part of it, once nothing moves any more. */
  async take(page: Page, name: string, clip?: Clip): Promise<void> {
    await this.keep(name, await still(page, name, clip));
  }

  /** The same as PNG, somewhere else in the repository: for a place that takes no WebP. */
  async takePng(page: Page, path: string, clip: Clip): Promise<void> {
    const png = await still(page, path, clip);
    const file = join(ROOT, path);
    const same = !process.env.ALL && existsSync(file) && readFileSync(file).equals(png);
    if (!same) writeFileSync(file, png);
    console.log(`  ${same ? 'same ' : 'taken'}  ${path} (${Math.round(png.length / 1000)} kB)`);
  }

  private async keep(name: string, png: Buffer): Promise<void> {
    const path = join(FOLDER, `${name}.webp`);
    // ALL=1 writes them again, whatever they look like.
    const old = !process.env.ALL && existsSync(path) ? readFileSync(path).toString('base64') : undefined;
    const { content, changed } = await this.page.evaluate(
      async ({ png, old, CORNER }) => {
        const read = async (type: string, content: string) => (await fetch(`data:image/${type};base64,${content}`)).blob();
        const pixels = async (picture: Blob) => {
          const image = await createImageBitmap(picture);
          const canvas = new OffscreenCanvas(image.width, image.height);
          const context = canvas.getContext('2d', { willReadFrequently: true });
          if (!context) throw new Error('no canvas');
          // Rounded, so that it sits well on any page.
          context.beginPath();
          context.roundRect(0, 0, image.width, image.height, CORNER);
          context.clip();
          context.drawImage(image, 0, 0);
          return { canvas, data: context.getImageData(0, 0, image.width, image.height).data };
        };
        const { canvas } = await pixels(await read('png', png));
        const blob = await canvas.convertToBlob({ type: 'image/webp', quality: 0.9 });
        const bytes = new Uint8Array(await blob.arrayBuffer());
        let text = '';
        for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192));
        let changed = 1;
        if (old) {
          // Both as they are written: WebP loses a little.
          const [now, then] = [await pixels(blob), await pixels(await read('webp', old))];
          if (then.data.length === now.data.length) {
            let different = 0;
            for (let i = 0; i < now.data.length; i += 4) {
              const gap = Math.max(...[0, 1, 2, 3].map((k) => Math.abs((now.data[i + k] ?? 0) - (then.data[i + k] ?? 0))));
              if (gap > 40) different += 1;
            }
            changed = different / (now.data.length / 4);
          }
        }
        return { content: btoa(text), changed };
      },
      { png: png.toString('base64'), old, CORNER },
    );
    const size = Buffer.byteLength(content, 'base64');
    if (changed <= SAME) {
      console.log(`  same   ${name}${changed ? ` (${(changed * 100).toFixed(4)} %)` : ''}`);
      return;
    }
    mkdirSync(FOLDER, { recursive: true });
    writeFileSync(path, Buffer.from(content, 'base64'));
    console.log(`  taken  ${name} (${Math.round(size / 1000)} kB${old ? `, ${(changed * 100).toFixed(4)} % changed` : ''})`);
  }
}
