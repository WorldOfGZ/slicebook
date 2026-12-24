import { readFile } from 'node:fs/promises';

import type { Page } from '@playwright/test';

import { createProject, expect, OWNER_STATE, test } from './fixtures';

test.use({ storageState: OWNER_STATE, cutOff: true, serviceWorkers: 'allow' });

const offline = (page: Page) => page.getByRole('heading', { name: 'Offline' });
/** The browser keeps the page once it has shown another one. */
const ready = (page: Page) => page.evaluate(() => navigator.serviceWorker.ready.then(() => undefined));
const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test('when nothing answers, a page says so and shows nothing of the library', async ({ page, context, checkAccessibility }) => {
  await page.goto('/projects');
  await expect(page.getByRole('heading', { name: 'Projects' })).toBeVisible();
  await ready(page);
  await context.setOffline(true);
  await page.goto('/projects');
  await expect(offline(page)).toBeVisible();
  await expect(page).toHaveURL('/projects');
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await checkAccessibility();
  }
  for (const [width, height] of [[320, 568], [844, 390], [2560, 1080]] as const) {
    await page.setViewportSize({ width, height });
    expect(await overflow(page), `${width} px`).toBe(0);
    await expect(page.getByRole('button', { name: 'Try again' })).toBeInViewport({ ratio: 1 });
  }
  // What the device holds: the page itself, and nothing that someone put in Slicebook.
  const kept = await page.evaluate(async () => {
    const all = await Promise.all((await caches.keys()).map(async (name) => (await caches.open(name)).keys()));
    return all.flat().map(({ url }) => new URL(url).pathname);
  });
  expect(kept).toContain('/offline.html');
  expect(kept.filter((path) => !/^\/(assets\/|offline\.html$|favicon\.svg$|theme\.js$)/.test(path))).toEqual([]);

  await context.setOffline(false);
  await expect(page.getByRole('heading', { name: 'Projects' })).toBeVisible({ timeout: 15_000 });
});

test('an open page is hidden while the connection is lost, then shows what is there now', async ({ page, context, browser }) => {
  await page.goto('/projects');
  await expect(page.getByRole('heading', { name: 'Projects' })).toBeVisible();
  await page.evaluate(() => Object.assign(window, { same: true }));
  await context.setOffline(true);
  await expect(offline(page)).toBeVisible();
  // Nothing under it can be read nor reached, menu included.
  const onTop = () => !!document.elementFromPoint(innerWidth / 2, 20)?.closest('dialog');
  expect(await page.evaluate(onTop)).toBe(true);
  for (let times = 0; times < 3; times += 1) {
    await page.keyboard.press('Tab');
    expect(await page.evaluate(() => !!document.activeElement?.closest('header, main, nav'))).toBe(false);
  }
  for (let times = 0; times < 3; times += 1) await page.keyboard.press('Escape');
  await expect(offline(page)).toBeVisible();

  const title = `Meanwhile ${Date.now()}`;
  const elsewhere = await browser.newContext({ storageState: OWNER_STATE });
  const other = await elsewhere.newPage();
  await createProject(other, title);
  await expect(other.getByRole('heading', { name: title })).toBeVisible();
  await elsewhere.close();

  await context.setOffline(false);
  await expect(page.getByRole('link', { name: title })).toBeVisible({ timeout: 15_000 });
  await expect(offline(page)).toHaveCount(0);
  expect(await page.evaluate(() => 'same' in window)).toBe(true);
});

test('what someone was typing is still there when the connection is back', async ({ page, context, checkAccessibility }) => {
  const title = `Kept ${Date.now()}`;
  await page.goto('/');
  await page.getByRole('button', { name: 'New project' }).first().click();
  await page.getByLabel('Title').fill(title);
  await context.setOffline(true);
  await expect(offline(page)).toBeVisible();
  await checkAccessibility();
  // The window under it does not take the click for a wish to close.
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(offline(page)).toBeVisible();
  await context.setOffline(false);
  await expect(offline(page)).toHaveCount(0, { timeout: 15_000 });
  await expect(page.getByLabel('Title')).toHaveValue(title);
  await page.getByLabel('Title').press('Enter');
  await expect(page.getByRole('heading', { name: title })).toBeVisible();
});

test('files come and go with the script of the offline page in place', async ({ page }) => {
  await page.goto('/');
  await ready(page);
  await createProject(page, `Watched ${Date.now()}`);
  expect(await page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
  // More than one piece.
  const buffer = Buffer.concat([Buffer.from('G28\n'), Buffer.alloc(9 * 1024 * 1024, '; a long comment\n')]);
  await page.getByRole('button', { name: 'Add files' }).first().click();
  await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles({ name: 'long.gcode', mimeType: 'text/plain', buffer });
  await page.getByRole('dialog').getByRole('button', { name: 'Send' }).click();
  await expect(page.getByRole('dialog')).toBeHidden({ timeout: 30_000 });
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: 'Download' }).first().click()]);
  expect(download.suggestedFilename()).toBe('v001_long.gcode');
  expect((await readFile(await download.path())).equals(buffer)).toBe(true);
});

test('Slicebook can be installed', async ({ page, context, browserName }) => {
  await page.goto('/settings');
  await expect(page.getByRole('heading', { name: 'Application' })).toBeVisible();
  const how = browserName === 'webkit' ? 'In the Share menu of the browser' : /menu of the browser, if it is there|its own window/;
  await expect(page.getByText(how)).toBeVisible();
  if (browserName !== 'chromium') return;
  await ready(page);
  const browser = await context.newCDPSession(page);
  expect(await browser.send('Page.getInstallabilityErrors')).toEqual({ installabilityErrors: [] });
  expect((await browser.send('Page.getAppManifest')).errors).toEqual([]);
});
