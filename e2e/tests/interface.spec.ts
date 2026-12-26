import { expect, fitsEveryScreen, OWNER_STATE, test } from './fixtures';

/** The pages, with the title that tells they are ready. */
const PAGES = [
  ['/', 'Home'],
  ['/projects', 'Projects'],
  ['/prints', 'Prints'],
  ['/settings', 'Two-step sign-in'],
  ['/settings/tokens', 'API tokens'],
  ['/settings/people', 'Accounts'],
  ['/settings/printers', 'Printers'],
  ['/settings/integrations', 'Integrations'],
  ['/settings/server', 'Server'],
  ['/settings/activity', 'Activity'],
  ['/settings/logs', 'Logs'],
  ['/settings/about', 'About Slicebook'],
] as const;

test.describe('signed in', () => {
  test.use({ storageState: OWNER_STATE });

  for (const [path, title] of PAGES) {
    test(`${path} is accessible and fits a narrow phone`, async ({ page, checkAccessibility }) => {
      for (const colorScheme of ['light', 'dark'] as const) {
        await page.emulateMedia({ colorScheme });
        await page.goto(path);
        await expect(page.getByRole('heading', { name: title })).toBeVisible();
        await checkAccessibility();
      }
      await page.setViewportSize({ width: 320, height: 640 });
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow).toBe(0);
    });
  }

  test('a window covers the navigation and is accessible', async ({ page, checkAccessibility }) => {
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme });
      await page.goto('/settings');
      await page.getByRole('button', { name: 'Turn on: Two-step sign-in' }).click();
      await expect(page.getByRole('dialog')).toBeVisible();
      await checkAccessibility();
    }
    // Not found by its role: an open window hides the page from screen readers too.
    const onTop = await page.locator('header nav').evaluate((nav: HTMLElement) => {
      // The window also turns clicks on the page off, which would hide a bar drawn over it.
      nav.style.pointerEvents = 'auto';
      const { x, y, width, height } = nav.getBoundingClientRect();
      return nav.contains(document.elementFromPoint(x + width / 2, y + height / 2));
    });
    expect(onTop).toBe(false);
  });

  test('the activity log tells what happened', async ({ page }) => {
    await page.goto('/settings/activity');
    await expect(page.getByText('Signed in').first()).toBeVisible();
  });

  test('the logs say what went wrong, here and on the server, and are ready to be shared', async ({ page }) => {
    await page.goto('/settings/logs');
    // On a phone the menu scrolls sideways, and this is its last entry.
    await expect(page.getByRole('link', { name: 'Logs' })).toBeInViewport({ ratio: 1 });
    // A script that fails, and an address that does not exist.
    const written = page.waitForResponse((answer) => answer.url().endsWith('/api/v1/logs') && answer.request().method() === 'POST');
    await page.evaluate(() => {
      const error = new RangeError('made on purpose, about "a gift for someone"');
      window.dispatchEvent(new ErrorEvent('error', { error }));
    });
    expect((await written).status()).toBe(204);
    await page.request.get('/api/v1/projects/0193e7a4-0000-7000-8000-000000000000');
    await page.getByRole('button', { name: 'Refresh' }).click();
    const lines = page.getByRole('listitem');
    await expect(lines.filter({ hasText: 'error=RangeError' }).first()).toContainText('about [text]');
    await expect(lines.filter({ hasText: 'code=not_found' }).first()).toBeVisible();

    await page.getByRole('button', { name: 'Export', exact: true }).click();
    const content = page.getByRole('dialog').getByLabel('Content');
    await expect(content).toHaveValue(/^Slicebook [\s\S]*Free: [\s\S]*error=RangeError[\s\S]*page=\/settings\/logs/);
    await expect(content).not.toHaveValue(/gift/);
    const [file] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('button', { name: 'Download' }).click(),
    ]);
    expect(file.suggestedFilename()).toMatch(/^slicebook-logs-[\d-]+\.txt$/);
  });
});

for (const colorScheme of ['light', 'dark'] as const) {
  test(`the sign-in page is accessible in ${colorScheme}`, async ({ page, checkAccessibility }) => {
    await page.emulateMedia({ colorScheme });
    await page.goto('/');
    await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
    await checkAccessibility();
  });
}

test('the sign-in page fits every screen', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  await fitsEveryScreen(page);
});

test.describe('in a French browser', () => {
  test.use({ locale: 'fr-FR' });

  test('the interface speaks French', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Connexion');
    await expect(page.locator('html')).toHaveAttribute('lang', 'fr');
  });
});

test('language and theme are remembered, and nothing is sent to the server', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Language').selectOption('fr');
  await page.getByLabel('Thème', { exact: true }).selectOption('dark');
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect(page.getByLabel('Langue')).toHaveValue('fr');
  expect(await page.context().cookies()).toEqual([]);
});

test('an unknown address offers a way back', async ({ page }) => {
  await page.goto('/no/such/page');
  await page.getByRole('link', { name: 'Back to the home page' }).click();
  await expect(page).toHaveURL('/sign-in');
});
