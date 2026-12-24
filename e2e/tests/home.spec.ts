import type { Page } from '@playwright/test';

import { expect, join, test } from './fixtures';

const COMPUTERS = [1024, 1180, 1280, 1440, 1920, 2560];

const create = (page: Page, titles: string[]) =>
  page.evaluate(async (all) => {
    const { csrf_token } = await (await fetch('/api/v1/session')).json();
    for (const title of all) {
      const headers = { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf_token };
      const answer = await fetch('/api/v1/projects', { method: 'POST', headers, body: JSON.stringify({ title }) });
      if (!answer.ok) throw new Error(`${answer.status}`);
    }
  }, titles);

/** How the projects in progress stand, and what goes out of the page. */
const measure = (page: Page) =>
  page.evaluate(() => {
    const tiles = [...document.querySelectorAll('.active ul > li')].map((one) => one.getBoundingClientRect());
    const { scrollWidth, clientWidth } = document.documentElement;
    return { tiles: tiles.length, rows: new Set(tiles.map(({ top }) => Math.round(top))).size, extra: scrollWidth - clientWidth };
  });

test('the projects in progress have one line, on every computer', async ({ page, browser, baseURL }) => {
  await join(browser, page, 'five calm badgers');
  // The longest words of the two languages are the French ones.
  const context = await browser.newContext({ baseURL, locale: 'fr-FR', storageState: await page.context().storageState() });
  const french = await context.newPage();
  await french.goto('/');
  await create(french, ['Lampe', 'Vase', 'Support de camera']);

  const line = french.locator('.home > .active');
  await french.setViewportSize({ width: 1440, height: 900 });
  await french.reload();
  await expect(french.getByRole('heading', { name: 'En cours' })).toBeVisible();
  // Three of them leave room next to them, for what the other column holds.
  const few = await line.boundingBox();
  expect(few?.width).toBeLessThan(1000);

  await create(french, ['Boite', 'Engrenage', 'Crochet']);
  await french.reload();
  await expect(french.getByRole('heading', { name: 'En cours' })).toBeVisible();
  expect((await line.boundingBox())?.width).toBeGreaterThan(1300);
  for (const width of COMPUTERS) {
    await french.setViewportSize({ width, height: 900 });
    expect(await measure(french), `${width} px`).toEqual({ tiles: 6, rows: 1, extra: 0 });
  }
  await context.close();
});
