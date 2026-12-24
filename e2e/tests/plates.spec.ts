import type { Locator, Page } from '@playwright/test';

import { type Placed, plateOf } from '../plate';
import { createProject, expect, OWNER_STATE, test } from './fixtures';

test.use({ storageState: OWNER_STATE });

/** Send a plate to a new project, and open the window that writes a print of it down. */
async function writeDown(page: Page, title: string, objects: readonly Placed[]): Promise<Locator> {
  await createProject(page, title);
  await page.getByRole('button', { name: 'Add files' }).first().click();
  const file = { name: `${title}.gcode`, mimeType: 'text/plain', buffer: plateOf(objects) };
  await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles(file);
  await page.getByRole('button', { name: 'Send' }).click();
  // The server reads files one at a time, those of the other tests too.
  await expect(page.getByText('1 h 00 min').first()).toBeVisible({ timeout: 20_000 });
  await page.getByRole('button', { name: 'Write a print down' }).first().click();
  const dialog = page.getByRole('dialog', { name: 'Write a print down' });
  await dialog.getByRole('radio', { name: 'Partial' }).check();
  return dialog;
}

/** Nothing comes out of the window, from a small phone to a wide screen. */
async function fits(page: Page, dialog: Locator): Promise<void> {
  const before = page.viewportSize();
  for (const width of [320, 390, 844, 2560]) {
    await page.setViewportSize({ width, height: 800 });
    expect(await dialog.evaluate((one) => one.scrollWidth - one.clientWidth), `${width} px`).toBe(0);
  }
  if (before) await page.setViewportSize(before);
}

test('what failed on a plate is ticked, and only its filament is lost', async ({ page, checkAccessibility }) => {
  const objects: Placed[] = [
    { name: 'body', grams: 30, at: [60, 150], half: [30, 20] },
    { name: 'left arm', grams: 10, at: [150, 150], half: 12 },
    { name: 'right arm', grams: 10, at: [150, 60], half: 12 },
  ];
  const dialog = await writeDown(page, `Figure ${Date.now()}`, objects);
  // As long as nobody says what failed, all of it is lost.
  await expect(dialog.getByText('Lost: 50 g out of 50 g')).toBeVisible();
  await dialog.getByRole('checkbox', { name: 'left arm' }).check();
  await expect(dialog.getByText('Lost: 10 g out of 50 g')).toBeVisible();
  await checkAccessibility();
  await fits(page, dialog);

  // The plan does the same as the list.
  const plan = dialog.locator('fieldset svg').first();
  await plan.locator('.piece').filter({ hasText: '1' }).click();
  await expect(dialog.getByRole('checkbox', { name: 'body' })).toBeChecked();
  await plan.locator('.piece').filter({ hasText: '1' }).click();
  await expect(dialog.getByRole('checkbox', { name: 'body' })).not.toBeChecked();
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(dialog).toBeHidden();
  const prints = page.getByRole('region', { name: 'Prints' });
  await expect(prints).toContainText('Failed: left arm');
  await expect(prints).toContainText('50 g, 10 g of it lost');

  // It can be corrected.
  await prints.getByRole('button', { name: /^Change/ }).click();
  const change = page.getByRole('dialog');
  await expect(change.getByRole('checkbox', { name: 'left arm' })).toBeChecked();
  await change.getByRole('checkbox', { name: 'right arm' }).check();
  await change.getByRole('button', { name: 'Save' }).click();
  await expect(prints).toContainText('50 g, 20 g of it lost');
});

test('a plate full of objects is touched on its plan', async ({ page, checkAccessibility }) => {
  const objects = Array.from({ length: 16 }, (_, at): Placed => ({
    name: `moon ${at + 1}`, grams: 2, at: [50 + (at % 4) * 40, 170 - Math.floor(at / 4) * 40], half: 15,
  }));
  const dialog = await writeDown(page, `Moons ${Date.now()}`, objects);
  await expect(dialog.getByText('16 objects')).toBeVisible();
  await dialog.getByRole('checkbox', { name: '6, moon 6' }).click();
  // With a keyboard too.
  await dialog.getByRole('checkbox', { name: '11, moon 11' }).press('Space');
  await expect(dialog.getByRole('checkbox', { checked: true })).toHaveCount(2);
  await expect(dialog.getByText('Lost: 4 g out of 32 g')).toBeVisible();
  await checkAccessibility();
  await fits(page, dialog);
});
