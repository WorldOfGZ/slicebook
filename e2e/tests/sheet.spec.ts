import type { Page } from '@playwright/test';

import { plateOf } from '../plate';
import { createProject, expect, fits, OWNER_STATE, test } from './fixtures';

test.use({ storageState: OWNER_STATE });

/** A project with two plates to print and a screw to buy. Returns its number. */
async function lamp(page: Page, mark: string): Promise<string> {
  await createProject(page, `Lamp ${mark}`);
  await page.getByRole('button', { name: 'Add files' }).first().click();
  const plate = (name: string, duration: string) => plateOf([{ name: `${name} ${mark}`, grams: 12, at: [110, 110], half: 20 }], duration);
  await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles([
    { name: 'arm.gcode', mimeType: 'text/plain', buffer: plate('arm', '1h 24m 0s') },
    { name: 'base.gcode', mimeType: 'text/plain', buffer: plate('base', '0h 36m 0s') },
  ]);
  await page.getByRole('dialog').getByRole('button', { name: 'Send' }).click();
  // The server reads files one at a time, those of the other tests too.
  await expect(page.getByRole('region', { name: 'Parts list' })).toContainText('2 h 00 min', { timeout: 20_000 });
  const id = new URL(page.url()).pathname.split('/').at(-1) ?? '';
  await page.evaluate(async ([id, mark]) => {
    const { csrf_token } = await (await fetch('/api/v1/session')).json();
    const post = async (path: string, body: object) => {
      const headers = { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf_token };
      const answer = await fetch(`/api/v1${path}`, { method: 'POST', headers, body: JSON.stringify(body) });
      if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
      return answer.json();
    };
    const screw = await post('/articles', { name: `M5 x 25 screw ${mark}`, category: `Screws ${mark}`, shape: 'screw', reference: 'DIN 912', link: 'https://www.example.com/m5', price: 7, pack: 50 });
    await post(`/projects/${id}/articles`, [{ article_id: screw.id, quantity: 4 }]);
  }, [id, mark] as const);
  return id;
}

test('a sheet follows what is printed and what is bought, down to the paper', async ({ page, isMobile, browserName, checkAccessibility }) => {
  test.slow();
  // The window of the browser cannot be closed from here.
  await page.addInitScript(() => (window.print = () => undefined));
  const mark = `${Date.now().toString(36)}${test.info().project.name[0]}`;
  const id = await lamp(page, mark);
  const look = async (list: 'To print' | 'To buy') => {
    if (isMobile) await page.getByRole('radio', { name: list }).check();
  };

  await page.reload();
  await page.getByRole('region', { name: 'Parts list' }).getByRole('link', { name: 'Build sheet' }).click();
  await expect(page.getByRole('heading', { name: 'Build sheet', level: 1 })).toBeVisible();
  const box = (name: string | RegExp) => page.getByRole('checkbox', { name });
  await expect(box(/^Print \d of/)).toHaveCount(2);
  await page.getByRole('button', { name: 'One object more' }).click();
  await expect(box(/^Print \d of/)).toHaveCount(4);
  await box('Print 2 of arm.gcode, v1').click();
  await expect(box('Print 2 of arm.gcode, v1')).toBeChecked();
  await expect(page.getByRole('status').filter({ hasText: 'left' })).toHaveText('3 prints, 2 h 36 min, 36 g left');
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await checkAccessibility();
  }
  await fits(page);

  // Eight for two objects.
  await look('To buy');
  const screw = box(`8 x M5 x 25 screw ${mark}`);
  await screw.click();
  await expect(screw).toBeChecked();
  await checkAccessibility();
  await fits(page);

  // It is kept. Going back to one object, there is still enough of everything.
  await page.reload();
  await expect(box('Print 2 of arm.gcode, v1')).toBeChecked();
  await expect(page.getByText('2 objects')).toBeVisible();
  await look('To buy');
  await expect(screw).toBeChecked();
  await page.getByRole('button', { name: 'One object less' }).click();
  await expect(box(`4 x M5 x 25 screw ${mark}`)).toBeChecked();

  // On paper: nothing but the sheet, and a screw of 30 mm with its head, whatever the screen.
  if (isMobile) await page.getByRole('button', { name: 'Actions on the sheet' }).click();
  await page.getByRole(isMobile ? 'menuitem' : 'button', { name: 'Print the sheet' }).click();
  await expect(page.locator('.printed')).toBeAttached();
  await page.emulateMedia({ media: 'print', colorScheme: 'dark' });
  await expect(page.locator('.printed').getByRole('heading', { name: `Lamp ${mark}`, includeHidden: true })).toBeVisible();
  await expect(page.locator('nav').first()).toBeHidden();
  const { screwWidth, ink, paper } = await page.locator('.printed').evaluate((sheet) => ({
    screwWidth: ((sheet.querySelector('.buy svg.article')?.getBoundingClientRect().width ?? 0) * 25.4) / 96,
    ink: getComputedStyle(sheet.querySelector('h1') ?? sheet).color,
    paper: getComputedStyle(sheet).backgroundColor,
  }));
  expect(screwWidth).toBeCloseTo(30.6, 0);
  expect([ink, paper]).toEqual(['rgb(0, 0, 0)', 'rgb(255, 255, 255)']);
  // The other browsers make no PDF.
  if (browserName === 'chromium') {
    const pdf = (await page.pdf({ format: 'A4' })).toString('latin1');
    expect(pdf.match(/\/MediaBox/g)).toHaveLength(1);
  }
  await page.emulateMedia({ media: null, colorScheme: null });
  await page.evaluate(() => window.dispatchEvent(new Event('afterprint')));
  await expect(page.locator('.printed')).toHaveCount(0);

  // Its code leads here, and everything can start again.
  await page.goto(`/b/${Buffer.from(id.replaceAll('-', ''), 'hex').toString('base64url')}`);
  await expect(page).toHaveURL(`/projects/${id}/sheet`);
  await expect(box(/^Print \d of/).first()).toBeVisible();
  if (isMobile) await page.getByRole('button', { name: 'Actions on the sheet' }).click();
  await page.getByRole(isMobile ? 'menuitem' : 'button', { name: 'Untick everything' }).click();
  const asked = page.getByRole('dialog', { name: 'Untick everything?' });
  await checkAccessibility();
  await asked.getByRole('button', { name: 'Untick everything' }).click();
  await expect(asked).toBeHidden();
  await expect(page.getByRole('checkbox', { checked: true })).toHaveCount(0);
  await page.getByRole('link', { name: `Lamp ${mark}` }).click();
  await expect(page.getByRole('heading', { name: `Lamp ${mark}`, level: 1 })).toBeVisible();
});
