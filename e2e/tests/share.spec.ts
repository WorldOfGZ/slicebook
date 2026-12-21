import { expect, test } from './fixtures';

test('the public page works when a proxy only opens /s/', async ({
  page,
  baseURL,
  checkAccessibility,
}) => {
  const refused: string[] = [];
  await page.route('**/*', async (route) => {
    const { pathname } = new URL(route.request().url());
    if (pathname.startsWith('/s/')) return route.continue();
    // Browsers ask for this on their own when a page names no icon.
    if (pathname !== '/favicon.ico') refused.push(pathname);
    return route.fulfill({ status: 403 });
  });
  const response = await page.goto(`${baseURL}/s/unknown-token`);
  expect(response?.status()).toBe(404);
  await expect(page.getByRole('heading')).toHaveText('This link leads nowhere');
  await checkAccessibility();
  expect(refused).toEqual([]);
});

test('the public page leaves nothing on the visitor device', async ({ page }) => {
  await page.goto('/s/unknown-token');
  await expect(page.getByRole('heading')).toBeVisible();
  expect(await page.context().cookies()).toEqual([]);
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0);
});
