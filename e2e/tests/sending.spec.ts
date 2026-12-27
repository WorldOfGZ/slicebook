import { expect, OWNER_STATE, test } from './fixtures';

test.use({ storageState: OWNER_STATE });

test('a slicer gets its address and its key from the page that knows the slicers', async ({
  page, isMobile, playwright, baseURL, checkAccessibility,
}) => {
  await page.goto('/settings');
  const change = page.getByRole('button', { name: 'Change: My slicers' });
  await expect(page.getByRole('heading', { name: 'Display' })).toBeVisible();
  // There are no slicers on a phone.
  if (isMobile) return expect(change).toHaveCount(0);

  await change.click();
  await page.getByRole('dialog', { name: 'My slicers' }).getByRole('button', { name: 'Set up sending' }).click();
  const dialog = page.getByRole('dialog', { name: 'Send from a slicer' });
  await dialog.getByLabel('Your slicer').selectOption('PrusaSlicer');
  await checkAccessibility();
  await dialog.getByRole('button', { name: 'Make the key' }).click();
  const key = await dialog.getByLabel('API Key / Password').inputValue();
  const address = await dialog.getByLabel('Hostname, IP or URL').inputValue();
  expect(address).toBe(`${baseURL}/s/send`);
  await checkAccessibility();
  // People come back from their slicer with a click, which does not lose the key.
  await page.mouse.click(5, 5);
  await expect(dialog).toBeVisible();

  // What the Test button of the slicer does.
  const slicer = await playwright.request.newContext({ extraHTTPHeaders: { 'X-Api-Key': key } });
  const answer = await slicer.get(`${address}/api/version`);
  expect(answer.status()).toBe(200);
  expect(await answer.json()).toMatchObject({ api: '0.1' });
  await expect(dialog.getByRole('link', { name: 'API tokens' })).toHaveCount(0);
  await dialog.getByRole('button', { name: 'Close' }).click();

  await page.goto('/settings/tokens');
  await expect(page.getByText('Send files from a slicer, no end date')).toBeVisible();
  await page.getByRole('button', { name: 'Revoke PrusaSlicer' }).click();
  const asked = page.getByRole('dialog', { name: 'Revoke PrusaSlicer?' });
  await asked.getByRole('button', { name: 'Revoke' }).click();
  // It closes once that is done. Until then, it hides the button behind it.
  await expect(asked).toBeHidden();
  await expect(page.getByRole('button', { name: 'Revoke PrusaSlicer' })).toHaveCount(0);
  expect((await slicer.get(`${address}/api/version`)).status()).toBe(401);
  await slicer.dispose();
});
