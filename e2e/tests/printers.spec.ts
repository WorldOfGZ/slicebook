import { execFileSync } from 'node:child_process';

import type { Locator, Page } from '@playwright/test';

import { labelOf, type Placed, plateOf } from '../plate';
import { createProject, expect, OWNER_STATE, test } from './fixtures';

test.use({ storageState: OWNER_STATE });
// One after the other: each changes the list of printers.
test.describe.configure({ mode: 'default' });

const CONTAINER = process.env.CONTAINER ?? 'slicebook-e2e';
const inContainer = (options: string[], ...command: string[]) =>
  execFileSync('docker', ['exec', ...options, '-u', '1000:1000', CONTAINER, ...command], { encoding: 'utf8' });

/** A pretend printer that answers like Moonraker. Asking for /do/... changes what it does. */
const PRINTER = `
import json, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit, parse_qs
now = {"state": "standby", "file": "", "at": 0, "stopped": []}
jobs, asked = [], []
about = {"size": 1, "estimated_time": 7200, "filament_total": 10, "filament_type": "PLA", "filament_weight": [20]}
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parts = urlsplit(self.path)
        query = {name: values[0] for name, values in parse_qs(parts.query).items()}
        found = None
        if parts.path == "/do/start":
            now.update(state="printing", file=query["file"], at=0.25, stopped=[])
            found = "ok"
        elif parts.path == "/do/stop":
            now["stopped"].append(query["what"])
            found = "ok"
        elif parts.path == "/do/end":
            jobs.insert(0, {"job_id": f"{len(jobs) + 1:06X}", "filename": now["file"], "status": "completed", "end_time": time.time(), "print_duration": 7500, "filament_used": 10, "metadata": about})
            now.update(state="complete")
            found = "ok"
        elif parts.path == "/do/asked":
            found = sorted(set(asked))
        elif parts.path == "/server/info":
            found = {"klippy_connected": True}
        elif parts.path == "/printer/objects/query":
            found = {"status": {"print_stats": {"state": now["state"], "filename": now["file"]}, "virtual_sdcard": {"progress": now["at"]}, "exclude_object": {"excluded_objects": now["stopped"]}}}
        elif parts.path == "/server/files/metadata":
            found = about
        elif parts.path == "/server/history/list":
            found = {"jobs": jobs}
        asked.append(self.command)
        content = json.dumps({"result": found}).encode()
        self.send_response(200 if found is not None else 404)
        self.send_header("content-length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)
    do_POST = do_PUT = do_DELETE = do_GET
    def log_message(self, *args): pass
HTTPServer(("127.0.0.1", 7997), Handler).serve_forever()
`;
const make = (what: string) =>
  inContainer(['-i'], 'python', '-c', `import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:7997/do/${what}").read().decode())`);

/** Nothing comes out of the window, nor out of the page, whatever the screen. */
async function fitsEverywhere(page: Page, dialog?: Locator): Promise<void> {
  for (const width of [320, 390, 1024, 2560]) {
    await page.setViewportSize({ width, height: 800 });
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(extra, `${width} px`).toBe(0);
    if (dialog) expect(await dialog.evaluate((one) => one.scrollWidth - one.clientWidth), `window at ${width} px`).toBe(0);
  }
  await page.setViewportSize({ width: 1280, height: 800 });
}

// After all the others (playwright.config.ts): it adds something to the home page of everyone.
test('a printer is followed from the server, and proposes to write its prints down', async ({ page, checkAccessibility }) => {
  // The server looks every 20 seconds at a printer that does nothing.
  test.setTimeout(360_000);
  inContainer(['-d'], 'python', '-c', PRINTER);
  const now = Date.now();
  const name = `gear ${now}`;
  const project = `Gearbox ${now}`;

  await createProject(page, project);
  await page.getByRole('button', { name: 'Add files' }).first().click();
  const file = { name: `${name}.stl`, mimeType: 'model/stl', buffer: Buffer.from('solid a\nendsolid a\n') };
  await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles(file);
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
  const address = page.url();

  // The browser of this test does not run in the container: it could not reach this address. The
  // server does, which is what makes a printer at home work behind a public address. That no page
  // asks anything elsewhere is checked by every test (fixtures.ts).
  await page.goto('/settings/printers');
  await page.getByRole('button', { name: 'Add a printer' }).click();
  // Each kind has its own fields.
  await page.getByLabel('Kind').selectOption('Bambu Lab');
  await expect(page.getByLabel('Access code')).toHaveAttribute('required');
  await fitsEverywhere(page, page.getByRole('dialog'));
  await checkAccessibility();
  await page.getByLabel('Kind').selectOption('Klipper / Moonraker');
  await page.getByLabel('Name').fill('U1');
  await page.getByLabel('Address').fill('http://127.0.0.1:7997');
  await checkAccessibility();
  await page.getByRole('dialog').getByRole('button', { name: 'Add a printer' }).click();
  await expect(page.getByText('Works', { exact: true })).toBeVisible();
  await expect(page.getByText('At rest. The home page will say')).toBeVisible();
  await checkAccessibility();

  // Something that is in no project: administrators see its name, and anyone who writes may say
  // where it comes from.
  make('start?file=a%20surprise_PLA_1h.gcode');
  await page.goto('/');
  await expect(page.getByText('U1 prints something else')).toBeVisible({ timeout: 40_000 });
  await expect(page.getByText('a surprise_PLA_1h.gcode')).toBeVisible();
  await fitsEverywhere(page);
  await checkAccessibility();
  await page.getByRole('button', { name: 'Choose its project: U1' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Project').selectOption(project);
  await expect(dialog.getByLabel('File')).toContainText(`${name}.stl, v1`);
  await fitsEverywhere(page, dialog);
  await checkAccessibility();
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText(`U1 prints ${project}`)).toBeVisible();
  await expect(page.getByText('surprise')).toHaveCount(0);

  // It is proposed at the end. After a no, the printer still remembers it.
  make('end');
  const offers = page.getByRole('region', { name: 'To write down?' });
  await expect(offers).toContainText(project, { timeout: 40_000 });
  await offers.getByRole('button', { name: `Do not write down: ${project}` }).click();
  await expect(offers).toBeHidden();
  await page.goto(address);
  await page.getByRole('button', { name: 'Write a print down' }).first().click();
  await dialog.getByRole('button', { name: 'Fill in from the printer' }).click();
  const last = dialog.getByRole('list', { name: 'Last prints of the printers' });
  await expect(last).toContainText('a surprise_PLA_1h.gcode');
  await fitsEverywhere(page, dialog);
  await checkAccessibility();
  await last.getByRole('button').click();
  await expect(dialog.getByText('Filled in with the print of')).toBeVisible();
  await expect(dialog.getByLabel('Hours')).toHaveValue('2');
  await expect(dialog.getByLabel('Filament (g)')).toHaveValue('20');
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('U1, 2 h 05 min, 20 g')).toBeVisible();
  // It is written down: there is nothing left to take.
  await page.getByRole('button', { name: 'Write a print down' }).first().click();
  await dialog.getByRole('button', { name: 'Fill in from the printer' }).click();
  await expect(dialog.getByText('No print to take')).toBeVisible();
  await page.keyboard.press('Escape');

  await page.goto('/');
  make(`start?file=${encodeURIComponent(`${name}_PLA_2h.gcode`)}`);
  await expect(page.getByText(`U1 prints ${project}`)).toBeVisible({ timeout: 40_000 });
  await expect(page.getByText('25 %, 1 h 30 min left')).toBeVisible();
  await checkAccessibility();

  make('end');
  await expect(offers).toContainText(project, { timeout: 40_000 });
  await expect(page.getByText('U1 prints')).toBeHidden();
  await expect(page.getByText('U1 at rest')).toBeVisible();
  await checkAccessibility();
  await fitsEverywhere(page);
  await offers.getByRole('button', { name: `Write down: ${project}`, exact: true }).click();
  await expect(dialog).toContainText('U1, 2 h 05 min, 20 g');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('U1, 2 h 05 min, 20 g')).toHaveCount(2);

  // A plate with several objects: someone stops one of them on the screen of the printer.
  const objects: Placed[] = [
    { name: 'wheel', grams: 6, at: [60, 60], half: 20 },
    { name: 'axle', grams: 4, at: [150, 60], half: [20, 5] },
    { name: 'cover', grams: 12, at: [60, 150], half: [30, 20] },
  ];
  const plate = `wheels ${now}.gcode`;
  await page.getByRole('button', { name: 'Add files' }).first().click();
  await dialog.getByLabel('Choose').first().setInputFiles({ name: plate, mimeType: 'text/plain', buffer: plateOf(objects) });
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(dialog).toBeHidden();
  await page.goto('/');
  make(`start?file=${encodeURIComponent(plate)}`);
  await expect(page.getByText(`U1 prints ${project}`)).toBeVisible({ timeout: 40_000 });
  make(`stop?what=${labelOf(objects, 'axle')}`);
  make('end');
  await expect(offers).toContainText('1 object of 3 stopped by the printer', { timeout: 40_000 });
  await checkAccessibility();
  await fitsEverywhere(page);
  await offers.getByRole('button', { name: `Write down: ${project}`, exact: true }).click();
  await expect(dialog.getByRole('radio', { name: 'Partial' })).toBeChecked();
  await expect(dialog.getByRole('checkbox', { name: 'axle' })).toBeChecked();
  // 2 g of the 22 were never laid down: the axle has lost what is left of its 4.
  await expect(dialog.getByText('Lost: 2 g out of 20 g')).toBeVisible();
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Failed: axle')).toBeVisible();

  // Then the same one again and again, and all of them are written down at once.
  await page.goto('/');
  make(`start?file=${encodeURIComponent(plate)}`);
  await expect(page.getByText(`U1 prints ${project}`)).toBeVisible({ timeout: 40_000 });
  for (let times = 0; times < 3; times += 1) make('end');
  await expect(offers).toContainText('3 finished prints', { timeout: 40_000 });
  await checkAccessibility();
  await fitsEverywhere(page);
  await offers.getByRole('button', { name: 'See them one by one' }).click();
  await expect(offers.getByRole('listitem')).toHaveCount(4);
  await checkAccessibility();
  await fitsEverywhere(page);
  await offers.getByRole('button', { name: `Write all down: ${project}` }).click();
  await expect(offers).toBeHidden();
  await page.goto(address);
  await expect(page.getByRole('region', { name: 'Prints' }).getByText(`${plate}, v1`)).toHaveCount(4);

  // From the beginning to the end, the printer was only read.
  expect(JSON.parse(make('asked')).result).toEqual(['GET']);

  await page.goto('/settings/printers');
  await page.getByRole('button', { name: 'Set up: U1' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Workshop');
  await page.getByRole('button', { name: 'Forget this printer' }).click();
  // The question comes over the window, which keeps what was typed after a no.
  const question = page.getByRole('dialog', { name: 'Forget U1?' });
  await expect(question).toContainText('erased for good');
  await checkAccessibility();
  await question.getByRole('button', { name: 'Cancel' }).click();
  await expect(question).toBeHidden();
  await expect(page.getByLabel('Name', { exact: true })).toHaveValue('Workshop');
  await page.getByRole('button', { name: 'Forget this printer' }).click();
  await question.getByRole('button', { name: 'Forget this printer' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByText('Nothing changes without them')).toBeVisible();
});

const GCODE = `; generated by PrusaSlicer 2.9.0 on 2026-12-21 at 22:45:13 UTC
; filament used [g] = 50
; estimated printing time (normal mode) = 10h 0m 0s
; printer_model = Old Faithful
G1 X1
`;

test('a printer that only files name has its own prices', async ({ page, checkAccessibility }) => {
  // A first try that failed may have left them on.
  await page.goto('/settings/integrations');
  const costs = page.getByRole('switch', { name: 'Cost' });
  await expect(costs).toBeVisible();
  if (await costs.isChecked()) await costs.click();
  await expect(costs).not.toBeChecked();
  const project = `Clock ${Date.now()}`;
  await createProject(page, project);
  await page.getByRole('button', { name: 'Add files' }).first().click();
  const file = { name: 'clock.gcode', mimeType: 'text/plain', buffer: Buffer.from(GCODE) };
  await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles(file);
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
  // The server reads files once they are there: until then, nobody knows which printer it names.
  await expect(page.getByText('10 h 00 min').first()).toBeVisible({ timeout: 20_000 });
  const address = page.url();
  // Without costs, printers are only there to be read.
  await page.goto('/settings/printers');
  await expect(page.getByRole('button', { name: 'Add a printer' })).toBeVisible();
  await expect(page.getByText('Old Faithful')).toHaveCount(0);
  await page.goto('/settings/integrations');
  await page.getByRole('switch', { name: 'Cost' }).click();
  await expect(page.getByRole('switch', { name: 'Cost' })).toBeChecked();

  await page.goto('/settings/printers');
  await expect(page.getByRole('listitem').filter({ hasText: 'Old Faithful' })).toContainText(/Not linked\. Named by \d+ files?\./);
  await checkAccessibility();
  await page.getByRole('button', { name: 'Set up: Old Faithful' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Purchase price').fill('900');
  await dialog.getByLabel('Upkeep').fill('100');
  await dialog.getByLabel('Hours you expect').fill('5000');
  await expect(dialog.locator('dl')).toContainText(/One hour\s*€0\.20/);
  await expect(dialog).toContainText('€1,000 over 5,000 h');
  await checkAccessibility();
  // What is linked is next to what it costs, and fields side by side are at the same height.
  const controls = dialog.locator('form').locator('input, select');
  for (const [width, columns, lines] of [[1280, 3, 3], [800, 2, 4], [390, 1, 7], [320, 1, 7]] as const) {
    await page.setViewportSize({ width, height: 800 });
    const at = await controls.evaluateAll((all) => all.map((one) => one.getBoundingClientRect()).map(({ left, top }) => [Math.round(left), Math.round(top)]));
    expect(new Set(at.map(([left]) => left)).size, `columns at ${width} px`).toBe(columns);
    expect(new Set(at.map(([, top]) => top)).size, `lines at ${width} px`).toBe(lines);
    expect(await dialog.evaluate((one) => one.scrollWidth - one.clientWidth), `${width} px`).toBe(0);
  }
  await page.setViewportSize({ width: 1280, height: 800 });
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByText('€0.20 an hour')).toBeVisible();
  await fitsEverywhere(page);

  // Ten hours of wear, and 50 g at the usual price.
  await page.goto(address);
  await page.getByRole('button', { name: 'See the details', exact: true }).click();
  await expect(dialog).toContainText('50 g, 10 h 00 min, rate of Old Faithful');
  await expect(dialog).toContainText('10 h 00 min at €0.20 an hour (€1,000 over 5,000 h)');
  await expect(dialog).toContainText(/Total cost\s*€3\.00/);
  await page.keyboard.press('Escape');

  await page.goto('/settings/printers');
  await page.getByRole('button', { name: 'Set up: Old Faithful' }).click();
  await page.getByRole('button', { name: 'Forget this printer' }).click();
  const question = page.getByRole('dialog', { name: 'Forget Old Faithful?' });
  await expect(question).toContainText('it stays in the list, at the usual prices');
  await question.getByRole('button', { name: 'Forget this printer' }).click();
  // Its files still name it.
  await expect(page.getByRole('button', { name: 'Set up: Old Faithful' })).toBeVisible();
  await expect(page.getByText('€0.20 an hour')).toBeHidden();
  await page.goto('/settings/integrations');
  await page.getByRole('switch', { name: 'Cost' }).click();
  await expect(page.getByRole('switch', { name: 'Cost' })).not.toBeChecked();
});
