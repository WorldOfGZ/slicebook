import type { Page } from '@playwright/test';

import { plateOf, type Settings } from '../plate';
import { createProject, expect, fits, OWNER_STATE, test } from './fixtures';

test.use({ storageState: OWNER_STATE });

const PLATE = [{ name: 'bracket', grams: 12, at: [110, 110], half: 20 }] as const;
const SETTINGS: Settings = {
  layer_height: 0.2, wall_loops: 2, sparse_infill_density: '15%', sparse_infill_pattern: 'grid', enable_support: 0, brim_type: 'no_brim', brim_width: 0,
  filament_settings_id: 'PETG', nozzle_temperature: 245, curr_bed_type: 'Textured PEI Plate', textured_plate_temp: 60, slow_down_layers: 0,
};

/** Send a version of the file, sliced in `minutes`: the page says so once it has read it. */
async function send(page: Page, button: string, name: string, minutes: number, settings: Settings): Promise<void> {
  await page.getByRole('button', { name: button, exact: true }).first().click();
  const buffer = plateOf(PLATE, `1h ${minutes}m 0s`, 'Voron 2.4', { ...SETTINGS, ...settings });
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Choose', { exact: true }).setInputFiles({ name, mimeType: 'text/plain', buffer });
  await dialog.getByRole('button', { name: 'Send' }).click();
  // The server reads files one at a time, those of the other tests too.
  await expect(page.getByText(`1 h ${minutes} min`).first()).toBeVisible({ timeout: 20_000 });
}

test('a good print tells the tries before it, and what changed from one to the next', async ({ page, checkAccessibility }) => {
  const name = `bracket-${Date.now()}.gcode`;
  await createProject(page, `Tries ${Date.now()}`);
  await send(page, 'Add files', name, 10, {});
  await send(page, 'Add a version', name, 20, { textured_plate_temp: 70 });
  await send(page, 'Add a version', name, 30, { textured_plate_temp: 70, brim_type: 'outer_only', brim_width: 5, slow_down_layers: 3 });
  await page.evaluate(async () => {
    const { csrf_token } = (await (await fetch('/api/v1/session')).json()) as { csrf_token: string };
    const project = `/api/v1${location.pathname}`;
    const { files } = (await (await fetch(project)).json()) as { files: { id: string }[] };
    const failed = { result: 'failed', cause: 'adhesion' };
    for (const [at, said] of [{ ...failed, notes: 'A corner lifted.' }, failed, { result: 'success' }].entries()) {
      const print = { version: { file_id: files[0]?.id, number: at + 1 }, printer: 'Voron 2.4', printed_at: `2026-12-1${at}T12:00:00Z`, ...said };
      const headers = { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf_token };
      const { ok, status } = await fetch(`${project}/prints`, { method: 'POST', headers, body: JSON.stringify(print) });
      if (!ok) throw new Error(`the print was refused: ${status}`);
    }
  });
  await page.reload();

  await page.getByRole('button', { name: 'Good in 3 tries' }).click();
  const dialog = page.getByRole('dialog', { name: 'From the first try to the good one' });
  await expect(dialog.getByText(name)).toBeVisible();
  const tries = dialog.locator('ol > li');
  await expect(tries).toHaveCount(3);
  await expect(tries.nth(0)).toContainText('Came off the plate');
  await expect(tries.nth(0)).toContainText('A corner lifted.');
  await expect(tries.nth(1)).toContainText('What changed');
  await expect(tries.nth(1)).toContainText('60 °C → 70 °C');
  await expect(tries.nth(1)).toContainText('All the others are the same.');
  await expect(tries.nth(2)).toContainText('None → Outside, 5 mm');
  await tries.nth(2).getByText('1 other setting changes too').click();
  await expect(tries.nth(2)).toContainText('slow_down_layers');
  await fits(page);
  for (const colorScheme of ['dark', 'light'] as const) {
    await page.emulateMedia({ colorScheme });
    await checkAccessibility();
  }
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  // The version that failed only says how it went.
  await page.getByRole('list', { name: `Versions of ${name}` }).getByRole('button', { name: 'Version 1' }).click();
  await expect(page.getByRole('button', { name: 'See the print' })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Good in/ })).toHaveCount(0);
});
