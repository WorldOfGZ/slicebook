import { randomInt } from 'node:crypto';

import { expect, inside, OWNER_STATE, test } from './fixtures';

test.use({ storageState: OWNER_STATE });

test('folders are imported, found, and come back from an export', async ({ page, checkAccessibility }) => {
  // A long way, up to three pages in five widths at the end.
  test.slow();
  const name = `Lamp ${Date.now().toString(36)}${randomInt(1000)}`;
  inside(
    `
import pathlib, sys
folder = pathlib.Path("/library/_import") / sys.argv[1]
folder.mkdir(parents=True)
(folder / "shade_v1.stl").write_text("solid a\\nendsolid a\\n")
(folder / "shade_v2.stl").write_text("solid b\\nendsolid b\\n")
(folder / "base.stl").write_text("solid c\\nendsolid c\\n")
(folder / "glue.md").write_text("Use the marmalade glue")
`,
    name,
  );
  await page.goto('/settings/import');
  const row = page.getByRole('listitem').filter({ hasText: name });
  await expect(row).toContainText('2 files, 1 note');
  await checkAccessibility();
  await row.getByRole('button', { name: `Import ${name}` }).click();
  await expect(page.getByRole('dialog')).toContainText('shade.stl (2 versions)');
  await checkAccessibility();
  await page.getByRole('dialog').getByRole('button', { name: 'Import', exact: true }).click();
  await row.getByRole('link', { name: 'Open the project' }).click();
  await expect(page.getByRole('heading', { name: 'base.stl, v1' })).toBeVisible();

  await page.getByRole('button', { name: 'Project actions' }).click();
  await page.getByRole('menuitem', { name: 'Change the project' }).click();
  await page.getByLabel('Tags').fill('light');
  await page.getByLabel('Tags').press('Enter');
  await page.getByLabel('Tags').fill('petg');
  await checkAccessibility();
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('list', { name: 'Tags' })).toContainText('petg');
  await checkAccessibility();

  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Project actions' }).click();
  await page.getByRole('menuitem', { name: 'Export (zip)' }).click();
  expect((await download).suggestedFilename()).toMatch(/^lamp-.*\.zip$/i);

  // Always there on a computer, behind a magnifier on a phone.
  const field = page.getByRole('combobox', { name: 'Words to look for' });
  const magnifier = page.getByRole('button', { name: 'Search' });
  const look = async (words: string) => {
    // One of them is there as soon as the page is.
    await expect(field.or(magnifier).first()).toBeVisible();
    if (!(await field.isVisible())) await magnifier.click();
    await field.fill(words);
  };
  await page.goto('/projects');
  await look(`marmalade ${name}`);
  const hit = page.getByRole('option').filter({ hasText: `Note of ${name}` });
  await expect(hit).toContainText('Use the marmalade glue');
  await checkAccessibility();
  await hit.click();
  await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible();

  // Other files of the project that is already on screen.
  for (const [file, heading] of [['shade.stl', 'shade.stl, v2'], ['base.stl', 'base.stl, v1']] as const) {
    await look(`${file} ${name}`);
    await page.getByRole('option').filter({ hasText: file }).click();
    await expect(page.getByRole('heading', { name: heading })).toBeVisible();
  }

  await look(`marmalade ${name}`);
  await field.press('Enter');
  const result = page.getByRole('link').filter({ hasText: `Note of ${name}` });
  await expect(result).toBeVisible();
  await checkAccessibility();
  await result.click();
  await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible();
  await page.goBack();
  await expect(result).toBeVisible();

  for (const width of [320, 390, 844, 1024, 1440]) {
    await page.setViewportSize({ width, height: 800 });
    for (const path of ['/search?q=marmalade', '/settings/import', '/settings/shares']) {
      await page.goto(path);
      await expect(page.getByRole('heading').first()).toBeVisible();
      const extra = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(extra, `${path} at ${width} px`).toBe(0);
    }
  }
});
