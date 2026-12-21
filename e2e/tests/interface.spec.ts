import { expect, test } from './fixtures';

for (const colorScheme of ['light', 'dark'] as const) {
  test(`the home page works and is accessible in ${colorScheme}`, async ({
    page,
    checkAccessibility,
  }) => {
    await page.emulateMedia({ colorScheme });
    await page.goto('/');
    await expect(page.getByRole('status')).toHaveText('Server running');
    await checkAccessibility();
  });
}

test.describe('in a French browser', () => {
  test.use({ locale: 'fr-FR' });

  test('the interface speaks French', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Slicebook est installé');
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
  await expect(page).toHaveURL('/');
});
