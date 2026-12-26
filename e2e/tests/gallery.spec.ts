import { expect, test } from './fixtures';

test.beforeEach(({ page }) => page.goto('/dev/ui').then(() => undefined));

for (const colorScheme of ['light', 'dark'] as const) {
  test(`components are accessible in ${colorScheme}`, async ({ page, checkAccessibility }) => {
    await page.emulateMedia({ colorScheme });
    await expect(page.getByRole('heading', { name: 'Components' })).toBeVisible();
    await checkAccessibility();
    await page.getByRole('button', { name: 'Open' }).click();
    await expect(page.getByRole('dialog', { name: 'Delete this version?' })).toBeVisible();
    await checkAccessibility();
  });
}

test('help opens on tap or hover and closes with the keyboard', async ({ page, isMobile }) => {
  const button = page.getByRole('button', { name: 'Help: Project name' });
  const tip = page.getByRole('dialog', { name: 'Project name' });
  await (isMobile ? button.tap() : button.hover());
  await expect(tip).toBeVisible();
  // A small panel over the page, not bare text across it.
  const panel = await tip.evaluate((node) => {
    const [box, style] = [node.getBoundingClientRect(), getComputedStyle(node.firstElementChild ?? node)];
    return {
      opaque: !/^rgba\(.*, 0\)$|transparent/.test(style.backgroundColor),
      narrow: box.width <= 300,
      inside: box.left >= 0 && box.right <= document.documentElement.clientWidth,
    };
  });
  expect(panel).toEqual({ opaque: true, narrow: true, inside: true });
  await page.keyboard.press('Escape');
  await expect(tip).toBeHidden();
});

for (const colorScheme of ['light', 'dark'] as const) {
  test(`a long list with colours is searched, in ${colorScheme}`, async ({ page, checkAccessibility, isMobile }) => {
    await page.emulateMedia({ colorScheme });
    const field = page.getByRole('button', { name: /^Spool/ });
    await expect(field).toContainText('Yellow');
    await (isMobile ? field.tap() : field.click());
    const search = page.getByRole('textbox', { name: 'Find a spool' });
    // On a phone, its keyboard would cover the list.
    await (isMobile ? expect(search).not.toBeFocused() : expect(search).toBeFocused());
    await checkAccessibility();
    const panel = page.getByRole('dialog', { name: 'Spool' });
    const box = () => panel.evaluate((node) => {
      const { top, right, bottom, left, height } = node.getBoundingClientRect();
      return { inside: top >= 0 && left >= 0 && right <= innerWidth && bottom <= innerHeight, height: Math.round(height) };
    });
    const before = await box();
    expect(before.inside).toBe(true);
    await search.fill('BLACK');
    await expect(panel.getByRole('option')).toHaveText(/^Black/);
    // Nothing moves under the finger while someone types.
    expect(await box()).toEqual(before);
    await search.press('Enter');
    await expect(panel).toBeHidden();
    await expect(field).toContainText('Black');
  });
}

test('the dialog keeps the focus and gives it back', async ({ page }) => {
  const opener = page.getByRole('button', { name: 'Open' });
  // With the keyboard, like whoever needs the focus back: Safari gives it to no button that is touched.
  await opener.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Delete this version?' });
  await expect(dialog).toBeVisible();
  for (let press = 0; press < 6; press += 1) await page.keyboard.press('Tab');
  expect(await dialog.evaluate((node) => node.contains(document.activeElement))).toBe(true);
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();
});

test('nothing overflows on a narrow phone', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  const overflow = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(await overflow()).toBe(0);
});

test('the font comes from the application', async ({ page }) => {
  // The browser asks for the font after the first text is laid out, so wait for it.
  await page.waitForFunction(() =>
    [...document.fonts].some((f) => f.family.includes('Archivo') && f.status === 'loaded'),
  );
  expect((await page.request.get('/licenses/archivo.txt')).ok()).toBe(true);
});
