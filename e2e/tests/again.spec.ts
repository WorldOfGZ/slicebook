import type { Page } from '@playwright/test';

import { plateOf } from '../plate';
import { createProject, expect, OWNER, OWNER_STATE, signIn, test } from './fixtures';

test.use({ storageState: OWNER_STATE });

/** A project whose only file is ready to be printed. */
async function sliced(page: Page): Promise<{ title: string; name: string }> {
  const title = `Bracket ${Date.now()} ${test.info().project.name}`;
  const name = `bracket-${Date.now()}.gcode`;
  await createProject(page, title);
  await page.getByRole('button', { name: 'Add files' }).click();
  const buffer = plateOf([{ name: 'bracket', grams: 12, at: [110, 110], half: 20 }], '1h 24m 0s');
  await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles({ name, mimeType: 'text/plain', buffer });
  await page.getByRole('button', { name: 'Send' }).click();
  // The server reads files one at a time, those of the other tests too.
  await expect(page.getByText('1 h 24 min').first()).toBeVisible({ timeout: 20_000 });
  return { title, name };
}

test('what is printed later stays on the list until it is done', async ({ page, checkAccessibility }) => {
  const { title, name } = await sliced(page);
  await page.getByRole('button', { name: 'Print again' }).click();
  const again = page.getByRole('dialog', { name: 'Print again' });
  await again.getByRole('button', { name: 'Print later' }).click();
  await expect(again.getByRole('status').filter({ hasText: 'On the list, once' })).toBeVisible();
  await checkAccessibility();

  await again.getByRole('link', { name: 'See the list' }).click();
  await expect(page.getByRole('heading', { name: 'Filament for the whole list' })).toBeVisible();
  const line = page.getByRole('listitem').filter({ hasText: title });
  await expect(line).toContainText(`${name}, v1`);
  await checkAccessibility();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBe(0);

  // The line leads to all it takes, and the print that is written down there takes it off.
  await line.getByRole('link', { name: title }).click();
  await expect(again).toBeVisible();
  await again.getByRole('button', { name: 'Write a print down' }).click();
  const print = page.getByRole('dialog', { name: 'Write a print down' });
  await print.getByRole('button', { name: 'Save' }).click();
  await expect(print).toBeHidden();
  await page.goto('/prints/planned');
  await expect(page.getByRole('radio', { name: 'To print' })).toBeChecked();
  await expect(page.getByRole('listitem').filter({ hasText: title })).toHaveCount(0);
});

test('a label is printed alone on its paper, and its address leads back, once signed in', async ({
  page, browser, baseURL, browserName, checkAccessibility,
}) => {
  // The window of the browser cannot be closed from here.
  await page.addInitScript(() => (window.print = () => undefined));
  const { title } = await sliced(page);
  await page.getByRole('button', { name: 'Project actions' }).click();
  await page.getByRole('menuitem', { name: 'Print a label' }).click();
  const label = page.getByRole('dialog', { name: 'Label' });
  await expect(label.getByRole('img', { name: /^QR code of/ })).toBeVisible();
  await checkAccessibility();
  // The other browsers make no PDF.
  if (browserName === 'chromium') {
    for (const [format, width, height] of [['50 x 30 mm', 50, 30], ['62 x 29 mm', 62, 29], ['A4 sheet, 24 labels of 70 x 37 mm', 210, 297]] as const) {
      await label.getByLabel('Format').selectOption(format);
      await label.getByRole('button', { name: 'Print', exact: true }).click();
      await expect(page.locator('.printed')).toBeAttached();
      const pdf = (await page.pdf({ preferCSSPageSize: true })).toString('latin1');
      const papers = [...pdf.matchAll(/\/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/g)].map(([, w, h]) => [w, h].map((points) => Math.round((Number(points) / 72) * 25.4)));
      expect(papers, format).toEqual([[width, height]]);
    }
  }

  // Someone scans it with a phone where nobody is signed in.
  const { project, file } = await page.evaluate(async (title) => {
    const found = ((await (await fetch('/api/v1/projects')).json()) as { id: string; title: string }[]).find((one) => one.title === title);
    const { files } = (await (await fetch(`/api/v1/projects/${found?.id}`)).json()) as { files: { id: string }[] };
    return { project: found?.id ?? '', file: files[0]?.id ?? '' };
  }, title);
  const short = (id: string) => Buffer.from(id.replaceAll('-', ''), 'hex').toString('base64url');
  const phone = await browser.newContext({ baseURL, locale: 'en-US', storageState: { cookies: [], origins: [] } });
  const other = await phone.newPage();
  await other.goto(`/p/${short(project)}/${short(file)}/1`);
  await expect(other.getByText(title)).toHaveCount(0);
  await signIn(other, OWNER.username, OWNER.password);
  await expect(other.getByRole('dialog', { name: 'Print again' })).toBeVisible();
  await expect(other.locator('h1')).toHaveText(title);
  await phone.close();
});
