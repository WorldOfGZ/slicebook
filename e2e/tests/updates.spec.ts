import type { Page } from '@playwright/test';

import { expect, OWNER_STATE, test } from './fixtures';

test.use({ storageState: OWNER_STATE });

const change = (text: string) => [`${text}.`, 'Another one, long enough to run over several lines on the screen of a phone.'];
const LATE = {
  enabled: true,
  checked_at: '2027-03-15T09:00:00Z',
  problem: null,
  installed: '1.0.0',
  available: '1.3.0',
  page: 'https://github.com/WorldOfGZ/slicebook/releases/tag/v1.3.0',
  releases: [
    { version: '1.3.0', date: '2027-03-14', features: change('Printers'), fixes: change('Search'), breaking: [] },
    { version: '1.2.0', date: '2027-02-20', features: change('Timelapses'), fixes: [], breaking: ['The container runs as user `1000`.'] },
    { version: '1.1.0', date: '2027-01-30', features: [], fixes: change('Tags'), breaking: [] },
  ],
  notes: [{ version: '1.0.0', date: null, features: change('Everything'), fixes: [], breaking: [] }],
};

interface Version {
  installed: string;
  available: string | null;
  asked: boolean;
  read: string | null;
}

/** What the server would say. It asks nobody here: the tests of the server cover it. */
async function pretend(page: Page, version: Version): Promise<void> {
  await page.route('**/api/v1/session', async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...((await response.json()) as object), version } });
  });
  await page.route('**/api/v1/updates/read', async (route) => {
    version.read = (route.request().postDataJSON() as { version: string }).version;
    await route.fulfill({ status: 204 });
  });
}

test('a page that was open during an update goes on with the new version', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Home', level: 1 })).toBeVisible();
  await page.evaluate(() => Object.assign(window, { old: true }));
  // What an update leaves: other scripts, and a server that says so.
  await page.route('**/assets/**', (route) => route.fulfill({ status: 404 }));
  await page.route('**/api/v1/health', (route) => route.fulfill({ headers: { 'X-Slicebook-Build': 'index-next.js' } }));
  await page.route('**/settings', async (route) => {
    await page.unroute('**/assets/**');
    await route.continue();
  });
  await page.getByRole('link', { name: 'Settings' }).first().click();
  await expect(page.getByRole('heading', { name: 'Settings', level: 1 })).toBeVisible();
  expect(await page.evaluate(() => 'old' in window)).toBe(false);
});

test('a new version is told, then read', async ({ page, checkAccessibility }) => {
  const version = { installed: '1.0.0', available: '1.3.0', asked: true, read: '1.0.0' };
  await pretend(page, version);
  await page.route('**/api/v1/updates', (route) => route.fulfill({ json: LATE }));
  await page.goto('/settings');
  const label = page.getByRole('button', { name: '1.3.0 available' });
  await expect(label).toBeVisible();
  // Another tab, or another device: what is read here is read there.
  const other = await page.context().newPage();
  await pretend(other, version);
  await other.goto('/settings');
  const same = other.getByRole('button', { name: '1.3.0 available' });
  await expect(same).toBeVisible();
  for (const width of [320, 1024, 2560]) {
    await page.setViewportSize({ width, height: 800 });
    await expect(label).toBeVisible();
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(extra, `${width} px`).toBe(0);
  }
  await label.click();
  const dialog = page.getByRole('dialog', { name: 'Slicebook 1.3.0 is available' });
  await expect(dialog).toContainText('To do before you update');
  await expect(dialog.getByRole('button', { name: /Version 1\.3\.0/ })).toHaveAttribute('aria-current', 'true');
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await checkAccessibility();
  }
  await page.setViewportSize({ width: 320, height: 640 });
  expect(await dialog.evaluate((one) => one.scrollWidth - one.clientWidth)).toBe(0);
  await dialog.getByRole('button', { name: /Version 1\.1\.0/ }).click();
  await expect(dialog).toContainText('Tags.');
  await dialog.getByRole('button', { name: 'Copy' }).click();
  await expect(dialog).toContainText('Copied');
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  // Read: it does not follow people from page to page.
  await expect(label).toHaveCount(0);
  await page.goto('/projects');
  await expect(page.getByRole('heading', { name: 'Projects' })).toBeVisible();
  await expect(label).toHaveCount(0);
  await other.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  await expect(same).toHaveCount(0);
});

test('GitHub is only asked after a yes', async ({ page, checkAccessibility }) => {
  const answers: unknown[] = [];
  await pretend(page, { installed: '1.0.0', available: null, asked: false, read: '1.0.0' });
  await page.route('**/api/v1/updates', async (route) => {
    answers.push(route.request().postDataJSON());
    await pretend(page, { installed: '1.0.0', available: null, asked: true, read: '1.0.0' });
    await route.fulfill({ json: { ...LATE, enabled: false, available: null, releases: [] } });
  });
  await page.goto('/');
  const question = page.getByRole('region', { name: 'Do you want to know about new versions?' });
  await expect(question).toContainText('neither your version');
  await checkAccessibility();
  await question.getByRole('button', { name: 'No, thank you' }).click();
  await expect(question).toBeHidden();
  expect(answers).toEqual([{ enabled: false }]);
});

test('the image brings what it changed', async ({ page, checkAccessibility }) => {
  await page.goto('/settings/server');
  await expect(page.getByRole('switch', { name: 'Ask GitHub once a day' })).not.toBeChecked();
  await page.getByRole('button', { name: "What's new: Version" }).click();
  const dialog = page.getByRole('dialog');
  // Whatever is being prepared, the versions that were published are there too.
  await dialog.getByRole('button', { name: /0\.1\.0/ }).click();
  await expect(dialog).toContainText('Foundations: container image');
  await checkAccessibility();
  // The account keeps that it was read, whatever the browser.
  const { version } = (await (await page.request.get('/api/v1/session')).json()) as { version: Version };
  expect(version.read).toBe(version.installed);
});
