import { createHash } from 'node:crypto';

import type { Page } from '@playwright/test';

import { expect, OWNER_STATE, test } from './fixtures';

test.use({ storageState: OWNER_STATE });

const WIDTHS = [320, 390, 844, 1024, 1440, 2560];
const cube = (words: string) => Buffer.from(`solid ${words}\nendsolid ${words}\n`.repeat(2000));

async function newProject(page: Page, title: string): Promise<string> {
  await page.goto('/');
  await page.getByRole('button', { name: 'New project' }).first().click();
  await page.getByLabel('Title').fill(title);
  await page.getByRole('button', { name: 'Create the project' }).click();
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible();
  return new URL(page.url()).pathname;
}

async function send(page: Page, button: string, comment: string, name: string, buffer: Buffer) {
  await page.getByRole('button', { name: button }).first().click();
  const files = { name, mimeType: 'application/octet-stream', buffer };
  await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles(files);
  await page.getByLabel('Comment').fill(comment);
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
}

async function fitsEveryWidth(page: Page): Promise<void> {
  const before = page.viewportSize();
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 800 });
    const extra = () =>
      page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(await extra(), `${width} px`).toBe(0);
  }
  if (before) await page.setViewportSize(before);
}

test('a file keeps all its versions', async ({ page, checkAccessibility }) => {
  await newProject(page, `Camera mount ${Date.now()}`);
  await send(page, 'Add files', 'First try', 'arm.stl', cube('first'));
  await send(page, 'Add a version', 'Stronger', 'arm final.stl', cube('second'));
  await expect(page.getByRole('heading', { name: 'arm.stl, v2' })).toBeVisible();
  await expect(page.getByText(createHash('sha256').update(cube('second')).digest('hex'))).toBeVisible();

  await page.getByRole('button', { name: /^Version 1/ }).click();
  const download = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Download' }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe('v001_arm.stl');
  const chunks: Buffer[] = [];
  for await (const chunk of await file.createReadStream()) chunks.push(chunk as Buffer);
  expect(Buffer.concat(chunks).equals(cube('first'))).toBe(true);

  await page.getByRole('button', { name: 'Actions on arm.stl' }).click();
  await page.getByRole('menuitem', { name: 'Restore this version' }).click();
  await expect(page.getByRole('heading', { name: 'arm.stl, v3' })).toBeVisible();
  await expect(page.getByText('same as v1')).toBeVisible();
  await checkAccessibility();
  await fitsEveryWidth(page);
});

test('a photo does not say where it was taken', async ({ page }) => {
  const path = await newProject(page, `Shelf ${Date.now()}`);
  const drawn = await page.evaluate(() => {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 400;
    return canvas.toDataURL('image/jpeg').split(',')[1] ?? '';
  });
  // What a phone adds after the first two bytes.
  const secret = Buffer.from('Exif\0\0GPS 48.8566 N 2.3522 E');
  const size = Buffer.alloc(2);
  size.writeUInt16BE(secret.length + 2);
  const jpeg = Buffer.from(drawn, 'base64');
  const photo = Buffer.concat([
    jpeg.subarray(0, 2), Buffer.from([0xff, 0xe1]), size, secret, jpeg.subarray(2),
  ]);

  const sent: Buffer[] = [];
  page.on('request', (request) => {
    if (request.method() === 'PUT') sent.push(request.postDataBuffer() ?? Buffer.alloc(0));
  });
  const input = page.locator('input[accept="image/*"]');
  await input.setInputFiles({ name: 'IMG_20261221.jpg', mimeType: 'image/jpeg', buffer: photo });
  await expect(page.getByRole('img', { name: 'Photo' })).toBeVisible();
  // Not even to the server.
  expect(sent.length).toBeGreaterThan(0);
  expect(Buffer.concat(sent).includes('GPS')).toBe(false);

  const [kept] = (await (await page.request.get(`/api/v1${path}`)).json()).photos;
  const content = await page.request.get(`/api/v1${path}/photos/${kept.id}/content`);
  expect(content.ok()).toBe(true);
  expect((await content.body()).includes('GPS')).toBe(false);
});

test('notes and links live with the project, which can be deleted', async ({ page, checkAccessibility }) => {
  const title = `Drawer ${Date.now()}`;
  await newProject(page, title);
  await page.getByRole('button', { name: 'New note' }).click();
  await page.getByLabel('Title').fill('Assembly');
  await page.getByLabel('Text').fill('Glue it **well**.');
  await page.getByRole('button', { name: 'Preview' }).click();
  await expect(page.getByRole('dialog').locator('strong')).toHaveText('well');
  await checkAccessibility();
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('heading', { name: 'Assembly' })).toBeVisible();

  await page.getByRole('button', { name: 'New link' }).click();
  await page.getByLabel('Address').fill('https://example.com/screw');
  await page.getByLabel('Title').fill('Screw');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('link', { name: 'Screw' })).toHaveAttribute('rel', /noreferrer/);

  await page.getByRole('button', { name: 'Project actions' }).click();
  // A menu opens after the page, outside its regions, as every menu of a browser does.
  await checkAccessibility('region');
  await page.getByRole('menuitem', { name: 'Delete the project' }).click();
  await page.getByRole('button', { name: 'Delete the project' }).click();
  await expect(page).toHaveURL('/projects');

  await page.getByRole('link', { name: 'Trash' }).click();
  await checkAccessibility();
  await fitsEveryWidth(page);
  await page.getByRole('button', { name: `Restore: ${title}` }).click();
  await expect(page.getByRole('heading', { name: 'Assembly' })).toBeVisible();
  await page.getByRole('link', { name: 'Projects' }).first().click();
  await expect(page.getByRole('heading', { name: 'Projects' })).toBeVisible();
  await checkAccessibility();
  await fitsEveryWidth(page);
});
