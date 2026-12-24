import type { Page } from '@playwright/test';

import { box, createProject, expect, join, OWNER_STATE, test } from './fixtures';

const WIDTHS = [320, 390, 844, 1024, 1440, 2560];
const PASSWORD = 'four loud herons';

const section = (page: Page) => page.locator('section').filter({ has: page.getByRole('heading', { name: 'To sort' }) });
const line = (page: Page, name: string) => section(page).getByRole('listitem').filter({ has: page.getByText(name, { exact: true }) });

/** What the browser tells the page when someone lets files go over it. */
async function drop(page: Page, files: Record<string, Buffer>): Promise<void> {
  const all = Object.entries(files).map(([name, content]) => [name, content.toString('base64')] as const);
  await page.evaluate((given) => {
    const dataTransfer = new DataTransfer();
    for (const [name, content] of given) {
      dataTransfer.items.add(new File([Uint8Array.from(atob(content), (one) => one.charCodeAt(0))], name));
    }
    for (const type of ['dragover', 'drop']) {
      document.body.dispatchEvent(new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer }));
    }
  }, all);
}

const pictures = (page: Page) =>
  section(page).getByRole('listitem').locator('img').evaluateAll((all) => all.filter((one) => (one as HTMLImageElement).naturalWidth > 0).length);

test('files wait on the home page until someone says where they go', async ({ page, browser, checkAccessibility }) => {
  await join(browser, page, PASSWORD);
  const title = `Lamp ${Date.now()}`;
  await createProject(page, title);
  await page.getByRole('button', { name: 'Add files' }).first().click();
  const first = { name: 'arm.stl', mimeType: 'application/octet-stream', buffer: box(20, 20, 20) };
  await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles(first);
  await page.getByRole('dialog').getByRole('button', { name: 'Send' }).click();
  await expect(page.getByRole('heading', { name: 'arm.stl, v1' })).toBeVisible();

  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Add files' })).toBeVisible();
  await expect(section(page)).toHaveCount(0);
  await drop(page, { 'arm_v2.stl': box(30, 20, 20), 'hook_with_a_name_that_does_not_end.stl': box(5, 40, 10), 'again.stl': first.buffer });
  await expect(section(page).getByRole('listitem')).toHaveCount(3);
  await expect(line(page, 'arm_v2.stl').getByRole('combobox')).toHaveValue(/\//);
  await expect(line(page, 'arm_v2.stl').locator('option:checked')).toHaveText(`Version 2 of arm.stl, in ${title}`);
  await expect(line(page, 'again.stl')).toContainText(`You already have it: ${title}, arm.stl, v1`);
  // Each is drawn out of sight, without opening it.
  await expect.poll(() => pictures(page), { timeout: 60_000 }).toBe(3);

  const before = page.viewportSize();
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 800 });
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(extra, `${width} px`).toBe(0);
  }
  if (before) await page.setViewportSize(before);
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await checkAccessibility();
  }

  await page.getByRole('button', { name: 'Take away: again.stl' }).click();
  await expect(page.getByRole('dialog')).toContainText(`The same file stays in ${title}`);
  await page.getByRole('dialog').getByRole('button', { name: 'Take away' }).click();
  await expect(line(page, 'again.stl')).toHaveCount(0);

  await page.getByRole('button', { name: 'Sort all' }).click();
  await expect(line(page, 'hook_with_a_name_that_does_not_end.stl')).toContainText('Sorted:');
  await expect(line(page, 'arm_v2.stl')).toContainText(`Sorted: ${title}, arm.stl, v2`);
  await line(page, 'arm_v2.stl').getByRole('link').click();
  await expect(page.getByRole('heading', { name: 'arm.stl, v2' })).toBeVisible();
  // Nothing waits any more.
  await page.goto('/');
  await expect(page.getByRole('link', { name: 'Hook with a name that does not end' }).first()).toBeVisible();
  await expect(section(page)).toHaveCount(0);
});

test('nobody else sees them, administrators included', async ({ page, browser }) => {
  await join(browser, page, PASSWORD);
  const name = `private-${Date.now()}.stl`;
  await expect(page.getByRole('button', { name: 'Add files' })).toBeVisible();
  await drop(page, { [name]: box(3, 4, 5) });
  await expect(line(page, name)).toBeVisible();
  const owner = await browser.newContext({ storageState: OWNER_STATE });
  const other = await owner.newPage();
  await Promise.all([other.waitForResponse('**/api/v1/waiting'), other.goto('/')]);
  await expect(other.getByRole('heading', { name: 'Home' })).toBeVisible();
  await expect(other.getByText(name)).toHaveCount(0);
  await owner.close();
});

test.describe('a phone that shares files', () => {
  test.use({ serviceWorkers: 'allow' });
  test.skip(({ browserName }) => browserName !== 'chromium', 'only Chrome on Android gives them to a web application');

  /** The form that the system sends to the installed application. */
  const share = (page: Page, name: string) =>
    page.evaluate((given) => {
      const form = Object.assign(document.createElement('form'), { action: '/shared', method: 'POST', enctype: 'multipart/form-data' });
      const input = Object.assign(document.createElement('input'), { type: 'file', name: 'files' });
      const transfer = new DataTransfer();
      transfer.items.add(new File([`solid ${given}\nendsolid ${given}\n`], given));
      input.files = transfer.files;
      form.append(input);
      document.body.append(form);
      form.submit();
    }, name);

  test.beforeEach(async ({ page, browser }) => {
    await join(browser, page, PASSWORD);
    await page.evaluate(() => navigator.serviceWorker.ready.then(() => undefined));
    await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
  });

  test('finds them in the list, and nothing stays on the device', async ({ page }) => {
    // A browser of the tests is never an installed application.
    await page.addInitScript(() => {
      const real = window.matchMedia.bind(window);
      window.matchMedia = (query) => real(query.replace('(display-mode: standalone)', 'all'));
    });
    await share(page, 'shared.stl');
    await expect(line(page, 'shared.stl')).toBeVisible();
    await expect(page).toHaveURL('/');
    const kept = await page.evaluate(async () => {
      const all = await Promise.all((await caches.keys()).map(async (name) => (await caches.open(name)).keys()));
      return all.flat().map(({ url }) => new URL(url).pathname);
    });
    expect(kept.filter((path) => path.includes('shared'))).toEqual([]);
    // Loaded again, it does not send the file twice.
    await page.reload();
    await expect(line(page, 'shared.stl')).toHaveCount(1);
  });

  test('is the only one that can: another page of the browser gives nothing', async ({ page }) => {
    await share(page, 'unasked.stl');
    await expect(page).toHaveURL('/');
    await expect(page.getByRole('button', { name: 'Add files' })).toBeVisible();
    await page.waitForLoadState('networkidle');
    await expect(section(page)).toHaveCount(0);
  });
});
