import { randomInt } from 'node:crypto';

import type { Browser, Page } from '@playwright/test';

import { answerCopies, box, createProject, expect, inside, OWNER_STATE, test } from './fixtures';

const AUTHOR = 'exported by Jane Doe';

/** Open a proxy on /s/ alone. Returns what the page asked for elsewhere. */
async function onlyShares(page: Page): Promise<string[]> {
  const refused: string[] = [];
  await page.route('**/*', async (route) => {
    const { pathname } = new URL(route.request().url());
    if (pathname.startsWith('/s/')) return route.continue();
    // Browsers ask for this on their own when a page names no icon.
    if (pathname !== '/favicon.ico') refused.push(pathname);
    return route.fulfill({ status: 403 });
  });
  return refused;
}

async function leavesNothing(page: Page): Promise<void> {
  expect(await page.context().cookies()).toEqual([]);
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0);
}

/** The owner, in a browser of their own: visitors have no session. */
async function asOwner<T>(browser: Browser, work: (page: Page) => Promise<T>): Promise<T> {
  const context = await browser.newContext({ storageState: OWNER_STATE });
  try {
    const page = await context.newPage();
    await answerCopies(page);
    return await work(page);
  } finally {
    await context.close();
  }
}

/** Create a project with one object, then a link to it. */
function shareProject(browser: Browser, title: string, fill?: (dialog: Page) => Promise<void>) {
  return asOwner(browser, async (page) => {
    await createProject(page, title);
    await page.getByRole('button', { name: 'Add files' }).first().click();
    const buffer = box(40, 30, 10, AUTHOR);
    const files = { name: 'arm.stl', mimeType: 'application/octet-stream', buffer };
    await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles(files);
    await page.getByRole('button', { name: 'Send' }).click();
    // Sent twice when another test already added the same object: slow on a busy computer.
    await expect(page.getByRole('heading', { name: 'arm.stl, v1' })).toBeVisible({ timeout: 30_000 });
    await page.getByRole('button', { name: 'Share', exact: true }).click();
    // The tests use plain HTTP, where a link rarely suits a visitor: the page says so first.
    await expect(page.getByRole('dialog')).toContainText('To share, move to HTTPS');
    await page.getByRole('button', { name: 'Share on my network' }).click();
    await fill?.(page);
    await page.getByRole('button', { name: 'Create the link' }).click();
    const link = page.getByLabel('Your link, shown only now');
    // The processor draws the object meanwhile, and those of the other tests.
    await expect(link).toHaveValue(/\/s\/.{20,}/, { timeout: 30_000 });
    return link.inputValue();
  });
}

test('an unknown link leads nowhere, and only needs /s/', async ({ page, checkAccessibility }) => {
  const refused = await onlyShares(page);
  const response = await page.goto('/s/unknown-token');
  expect(response?.status()).toBe(404);
  await expect(page.getByRole('heading')).toHaveText('This link leads nowhere');
  await checkAccessibility();
  await leavesNothing(page);
  expect(refused).toEqual([]);
});

test('a visitor sees a project when a proxy only opens /s/', async ({ browser, page, checkAccessibility }) => {
  // Without a graphics card, everything is drawn by the processor.
  test.slow();
  const title = `Shared mount ${Date.now()}${randomInt(1000)}`;
  const link = await shareProject(browser, title);
  const refused = await onlyShares(page);
  expect((await page.goto(link))?.status()).toBe(200);
  await expect(page.getByRole('heading', { name: title })).toBeVisible();
  await expect(page.getByRole('img', { name: 'arm.stl' })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole('button', { name: 'Enlarge' })).toBeVisible();
  await expect(page.getByText('Who runs this site: The workshop, workshop@example.com')).toBeVisible();
  await checkAccessibility();

  await page.getByRole('button', { name: 'Enlarge' }).click();
  const large = page.getByRole('dialog', { name: 'arm.stl' });
  await expect(large).toBeVisible();
  await page.goBack();
  await expect(large).toBeHidden();
  await expect(page.getByRole('heading', { name: title })).toBeVisible();

  // A phone would keep the error as if it were the file.
  const json = { code: 'file_missing', message: 'gone', fields: [] };
  await page.route('**/files/*?view=1', (route) => route.fulfill({ status: 404, json }));
  await page.getByRole('link', { name: 'Download arm.stl' }).click();
  await expect(page.getByRole('alert')).toContainText('This download did not work.');
  await checkAccessibility();
  await page.unroute('**/files/*?view=1');

  const download = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Download arm.stl' }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe('arm.stl');
  const chunks: Buffer[] = [];
  for await (const chunk of await file.createReadStream()) chunks.push(chunk as Buffer);
  const given = Buffer.concat(chunks);
  // The same object, without its author.
  expect(given.includes('Jane Doe')).toBe(false);
  expect(given.subarray(80).equals(box(40, 30, 10).subarray(80))).toBe(true);

  for (const width of [320, 390, 844, 1024, 1440, 2560]) {
    await page.setViewportSize({ width, height: 800 });
    const extra = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(extra, `${width} px`).toBe(0);
  }
  await leavesNothing(page);
  expect(refused).toEqual([]);

  // Once withdrawn, it answers as if it had never been.
  await asOwner(browser, async (owner) => {
    await owner.goto('/settings/shares');
    const row = owner.getByRole('listitem').filter({ hasText: title });
    await expect(row).toContainText('1 download');
    await row.getByRole('button', { name: /^Withdraw/ }).click();
    await owner.getByRole('dialog').getByRole('button', { name: 'Withdraw' }).click();
    // The list is out of reach while a window is open, and would look empty too early.
    await expect(owner.getByRole('dialog')).toHaveCount(0);
    await expect(row).toBeHidden();
  });
  await sameAsUnknown(page, link);
});

/** A dead link and one that never was: same status, same body, same headers. */
async function sameAsUnknown(page: Page, link: string): Promise<void> {
  const unknown = link.replace(/\/s\/.*/, `/s/${'x'.repeat(43)}`);
  for (const path of ['', '/data', '/all', '/files/abc', '/photo/abc']) {
    const answers = [];
    for (const address of [link, unknown]) {
      const answer = await page.request.get(address + path);
      const { date: _date, ...headers } = answer.headers();
      answers.push({ status: answer.status(), body: await answer.text(), headers });
    }
    expect(answers[0]?.status, path).toBe(404);
    expect(answers[0], path).toEqual(answers[1]);
  }
  await page.goto(link);
  await expect(page.getByRole('heading')).toHaveText('This link leads nowhere');
}

test('an expired link does not say that it was one', async ({ browser, page }) => {
  test.slow();
  const title = `Expired ${Date.now()}${randomInt(1000)}`;
  const link = await shareProject(browser, title);
  inside(
    `
import sqlite3, sys
with sqlite3.connect("/data/slicebook.db", timeout=30) as db:
    db.execute("UPDATE shares SET expires_at = '2026-01-01 00:00:00.000000' WHERE project_id ="
               " (SELECT id FROM projects WHERE title = ?)", sys.argv[1:])
    assert db.execute("SELECT changes()").fetchone() == (1,)
`,
    title,
  );
  await sameAsUnknown(page, link);
});

test('a password is asked, and not kept', async ({ browser, page, checkAccessibility }) => {
  test.slow();
  const link = await shareProject(browser, `Secret ${Date.now()}${randomInt(1000)}`, async (owner) => {
    await owner.getByText('Password and other options').click();
    await owner.getByLabel('Password (optional)').fill('open sesame');
  });
  await page.goto(link);
  await expect(page.getByRole('heading', { name: 'This link is protected' })).toBeVisible();
  await checkAccessibility();
  await page.getByLabel('Password', { exact: true }).fill('wrong');
  await page.getByRole('button', { name: 'Open' }).click();
  await expect(page.getByRole('alert')).toBeVisible();
  await page.getByLabel('Password', { exact: true }).fill('open sesame');
  await page.getByRole('button', { name: 'Open' }).click();
  await expect(page.getByRole('heading', { name: /^Secret/ })).toBeVisible();
  await expect(page.getByRole('img', { name: 'arm.stl' })).toBeVisible({ timeout: 30_000 });
  await leavesNothing(page);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'This link is protected' })).toBeVisible();
});
