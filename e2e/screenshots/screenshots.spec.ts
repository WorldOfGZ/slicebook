import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { type BrowserContext, expect, type Locator, type Page, test } from '@playwright/test';

import { labelOf, type Placed, plateOf } from '../plate';
import { takeBanners } from './banner';
import { Api, fill, HERE, inside, pretend, type Project, ROOT, settle, sql } from './instance';
import { Album } from './picture';

/** What is in the address bar of a visitor. The answers come from the container. */
const ADDRESS = 'https://prints.example.com';
const NOW = new Date('2026-12-22T14:30:00Z');

/** What the server did at an hour of its own, at the hour of the pictures. */
type Answer = Record<string, unknown>;
const AT_THAT_TIME: Record<string, (answer: never) => unknown> = {
  // The printer ended a moment ago.
  '/api/v1/offers': (offers: Answer[]) => offers.map((one) => ({ ...one, printed_at: '2026-12-22T14:10:00Z' })),
  // Slicebook has been there for a while.
  '/api/v1/backups': (known: Answer) => ({
    ...known,
    copies: Array.from({ length: 7 }, (_, day) => ({ name: `${day}`, made_at: `2026-12-${22 - day}T03:12:00Z`, size: 1_240_000 })),
  }),
  '/api/v1/library/check': ({ last, ...rest }: { last: Answer }) => ({ ...rest, last: { ...last, ended_at: '2026-12-20T09:41:00Z' } }),
};

/** Open the instance at a public address, as if a proxy was in front of it. */
async function publish(context: BrowserContext): Promise<void> {
  await context.route(`${ADDRESS}/**`, async (route) => {
    const { pathname, search } = new URL(route.request().url());
    const headers = { ...(await route.request().allHeaders()), 'x-forwarded-proto': 'https' };
    const response = await route.fetch({ url: `${HERE}${pathname}${search}`, headers, maxRedirects: 0, maxRetries: 3 });
    const moved = AT_THAT_TIME[pathname];
    if (moved) await route.fulfill({ json: moved((await response.json()) as never) });
    else await route.fulfill({ response });
  });
}

const button = (page: Page | Locator, name: string | RegExp) => page.getByRole('button', { name, exact: true });
const dialog = (page: Page) => page.getByRole('dialog');

/** A part of the page, with some of what is around it. */
async function around(part: Locator, margin = 40): Promise<{ x: number; y: number; width: number; height: number }> {
  const box = await part.boundingBox();
  if (!box) throw new Error('nothing to frame');
  return { x: box.x - margin, y: box.y - margin, width: box.width + 2 * margin, height: box.height + 2 * margin };
}

/** The page from its top to the end of a part. */
async function downTo(part: Locator): Promise<{ x: number; y: number; width: number; height: number }> {
  const box = await part.boundingBox();
  if (!box) throw new Error('nothing to frame');
  const width = part.page().viewportSize()?.width ?? 0;
  return { x: 0, y: 0, width, height: box.y + box.height + 40 };
}

/** The last changed comes first in the lists. */
const ORDER = [
  'Camera mount', 'Home server case', 'Spiral vase', 'Feeder gear', 'Drawer tray', 'Oven knob', 'Wall hook', 'Cable clip, 18 mm',
];

/** Name, category, drawing, reference, price of how many, and how many some projects take. */
const SHOP = 'https://www.example.com/';
const SUPPLIES: [string, string, string, string, number | null, number, Record<string, number>][] = [
  ['M3 x 8 screw', 'Screws', 'screw', 'DIN 912', 5, 100, { 'Drawer tray': 4, 'Home server case': 6 }],
  ['M3 x 12 screw', 'Screws', 'screw', 'DIN 912', 6, 100, { 'Home server case': 8, 'Wall hook': 2 }],
  ['M4 x 16 countersunk screw', 'Screws', 'screw', 'DIN 7991', 4.5, 50, { 'Wall hook': 2 }],
  ['M5 x 25 screw', 'Screws', 'screw', 'DIN 912', 7, 50, { 'Oven knob': 1 }],
  ['M3 x 5.7 threaded insert', 'Threaded inserts', 'insert', 'IF-M3-57', 9, 100, { 'Home server case': 8 }],
  ['M4 x 8.1 threaded insert', 'Threaded inserts', 'insert', 'IF-M4-81', 6, 50, { 'Wall hook': 2 }],
  ['Magnet 6 x 3 mm', 'Magnets', 'disc', 'N35', 2.4, 20, { 'Drawer tray': 4, 'Cable clip, 18 mm': 2 }],
  ['Magnet 10 x 2 mm', 'Magnets', 'disc', 'N52', 3.6, 20, {}],
  ['Bearing 608', 'Bearings', 'bearing', '608-2RS', 8.5, 10, { 'Feeder gear': 1 }],
  ['Ball head', 'Photo', 'box', '', 7.5, 1, {}],
];
/** Described once, before anyone needs them in the pictures. */
async function describeSupplies(api: Api, projects: Map<string, Project>): Promise<void> {
  for (const [name, category, shape, reference, price, pack, uses] of SUPPLIES) {
    const { id } = await api.call<{ id: string }>('POST', '/articles', { name, category, shape, reference, link: SHOP, price, pack });
    for (const [title, quantity] of Object.entries(uses)) {
      await api.call('POST', `/projects/${projects.get(title)?.id}/articles`, [{ article_id: id, quantity }]);
    }
  }
}

/** People, integrations and a printer at work. */
async function furnish(api: Api, projects: Map<string, Project>): Promise<void> {
  for (const [username, role] of [['sam', 'member'], ['noor', 'viewer']] as const) {
    const { path } = await api.call<{ path: string }>('POST', '/links', { role });
    await new Api().call('POST', '/links/join', { secret: path.split('#')[1], username, password: 'four loud herons' });
  }
  const camera = projects.get('Camera mount')?.id;
  await api.call('PUT', `/projects/${camera}/members`, { username: 'sam', role: 'editor' });
  pretend();
  const cost = {
    currency: 'EUR', filament_price: 22, power: 110, electricity_price: 0.25, machine_price: 0.1,
    preparation: 5, hourly_price: 15, failures: 8, margin: 40, tax: 20,
    materials: { ASA: 28 },
  };
  await api.call('PUT', '/integrations/cost', { enabled: true, settings: cost });
  await expect
    .poll(async () => {
      const settings = { address: 'http://127.0.0.1:7912' };
      return (await api.call<{ state: { problem: string | null } }>('PUT', '/integrations/spoolman', { enabled: true, settings })).state.problem;
    })
    .toBeNull();
  // An hour of the first one costs what the usual one does. The other one is not linked.
  await api.call('POST', '/printers', {
    kind: 'moonraker', name: 'Workshop printer', settings: { address: 'http://127.0.0.1:7125' }, costs: { price: 250, upkeep: 50, hours: 3000 },
  });
  await api.call('POST', '/printers', { name: 'Travel printer', costs: { price: 200, upkeep: 40, hours: 4000, power: 80 } });
  // A print of a project ends once the printer is known.
  const printing = async () => (await api.call<{ activity: string }[]>('GET', '/printers'))[0]?.activity;
  await expect.poll(printing, { timeout: 30_000 }).toBe('printing');
  inside('touch', '/tmp/ended');
  await expect.poll(async () => (await api.call<unknown[]>('GET', '/offers')).length, { timeout: 60_000 }).toBe(1);
  await describeSupplies(api, projects);
  sql(...ORDER.map((title, at) => `UPDATE projects SET updated_at = '2026-12-${20 - at} 10:00:00' WHERE title = '${title}'`));
}

/** What makes a whole feeder, on one plate. */
const FEEDER: Placed[] = [
  { name: 'gear', grams: 14, at: [66, 142], half: 34 },
  { name: 'idler', grams: 6, at: [150, 162], half: 20 },
  { name: 'body', grams: 31, at: [140, 92], half: [42, 26] },
  { name: 'lever', grams: 9, at: [66, 66], half: [12, 30] },
];

/** Grams of each month of the year, and what of them was lost. */
const YEAR = [
  [420, 60], [610, 35], [380, 120], [900, 80], [740, 0], [520, 45], [310, 20], [280, 0], [860, 150], [1120, 70], [940, 0], [610, 90],
] as const;

/** A year of prints, and what they used. The last picture: they would be in the lists of the others. */
async function takeYear(album: Album, page: Page, api: Api): Promise<void> {
  const { id } = await api.call<{ id: string }>('POST', '/projects', { title: 'Shelf brackets' });
  const spools = await api.call<{ id: string; name: string }[]>('GET', '/spools');
  // The more a spool is used, the more often it is here.
  const used = ['Yellow', 'Graphite', 'White', 'Yellow', 'Rust', 'Yellow', 'Blue', 'Graphite', 'White', 'Lilac', 'Rust', 'Moss'];
  for (const [at, [grams, lost]] of YEAR.entries()) {
    for (const part of [0, 1, 2]) {
      const spool = spools.find(({ name }) => name.endsWith(used[(at + 5 * part) % used.length] ?? ''));
      const own = Math.round(grams / 3);
      const failed = part === 1 && lost ? { result: 'partial', cause: 'adhesion', lost } : {};
      await api.call('POST', `/projects/${id}/prints`, {
        result: 'success', printed_at: `2026-${String(at + 1).padStart(2, '0')}-${10 + part * 4}T16:20:00Z`,
        printer: 'Workshop printer', seconds: own * 160, grams: own, spools: [{ id: spool?.id, grams: own }], ...failed,
      });
    }
  }
  await page.setViewportSize({ width: 1280, height: 1132 });
  await page.goto(`${ADDRESS}/filament/statistics`);
  await expect(page.getByRole('heading', { name: 'Month by month' })).toBeVisible();
  await album.take(page, 'statistics');
}

/** A partial print, and what a project says of its prints. */
async function takePlate(album: Album, page: Page, api: Api): Promise<void> {
  const name = 'feeder_PETG_2h40m.gcode';
  const { id } = await api.call<{ id: string }>('POST', '/projects', { title: 'Filament feeder' });
  await page.setViewportSize({ width: 1280, height: 1500 });
  await page.goto(`${ADDRESS}/projects/${id}`);
  await button(page, 'Add files').first().click();
  const file = { name, mimeType: 'text/plain', buffer: plateOf(FEEDER, '2h 40m 0s', 'Workshop printer') };
  await dialog(page).getByLabel('Choose', { exact: true }).setInputFiles(file);
  await button(dialog(page), 'Send').click();
  await expect(page.getByText('2 h 40 min').first()).toBeVisible({ timeout: 20_000 });
  const [plate] = (await api.call<Project>('GET', `/projects/${id}`)).files;
  const failed = { result: 'partial', cause: 'adhesion', failed_pieces: [labelOf(FEEDER, 'idler')], lost: 6 };
  for (const [day, said] of [[14, {}], [16, {}], [19, failed]] as const) {
    await api.call('POST', `/projects/${id}/prints`, {
      result: 'success', version: { file_id: plate?.id, number: 1 }, printer: 'Workshop printer',
      printed_at: `2026-12-${day}T16:20:00Z`, seconds: 9600 + day * 10, grams: 60, ...said,
    });
  }
  await page.reload();
  const prints = page.getByRole('region', { name: 'Prints' });
  await expect(prints.getByText('Failed: idler')).toBeVisible();
  await prints.scrollIntoViewIfNeeded();
  await album.take(page, 'spent', await around(prints, 24));

  await button(prints, 'Write a print down').click();
  await dialog(page).getByRole('radio', { name: 'Partial' }).check();
  await dialog(page).getByLabel('Cause').selectOption({ label: 'Came off the plate' });
  await dialog(page).getByRole('checkbox', { name: 'idler' }).check();
  await album.take(page, 'partial', await around(dialog(page)));
}

/** What an arm that came off the plate took to come out well. */
const TRIES = [
  { day: 14, minutes: 6, settings: { brim_type: 'no_brim', brim_width: 0, wall_loops: 2, textured_plate_temp: 60 }, notes: 'A corner lifted from the first layers.' },
  { day: 16, minutes: 12, settings: { brim_type: 'no_brim', brim_width: 0 }, notes: 'Better, but it came off in the end.' },
  { day: 19, minutes: 18, settings: {}, notes: 'Solid. Like this from now on.' },
];
async function takeTries(album: Album, page: Page, api: Api): Promise<void> {
  const { id } = await api.call<{ id: string }>('POST', '/projects', { title: 'Rail arm' });
  const last = readFileSync(join(ROOT, 'docs/examples/library/camera-mount/arm.gcode/v001_arm.gcode'), 'utf8');
  await page.setViewportSize({ width: 1280, height: 1100 });
  await page.goto(`${ADDRESS}/projects/${id}`);
  for (const [at, { minutes, settings }] of TRIES.entries()) {
    const text = Object.entries(settings).reduce((all, [name, value]) => all.replace(new RegExp(`^; ${name} = .*$`, 'm'), `; ${name} = ${value}`), last);
    await button(page, at ? 'Add a version' : 'Add files').first().click();
    const buffer = Buffer.from(text.replace('2h 18m 0s', `2h ${minutes}m 0s`));
    await dialog(page).getByLabel('Choose', { exact: true }).setInputFiles({ name: 'arm.gcode', mimeType: 'text/plain', buffer });
    await button(dialog(page), 'Send').click();
    await expect(page.getByText(`2 h ${String(minutes).padStart(2, '0')} min`).first()).toBeVisible({ timeout: 20_000 });
  }
  const [arm] = (await api.call<Project>('GET', `/projects/${id}`)).files;
  for (const [at, { day, notes }] of TRIES.entries()) {
    await api.call('POST', `/projects/${id}/prints`, {
      ...(at < 2 ? { result: 'failed', cause: 'adhesion' } : { result: 'success' }), version: { file_id: arm?.id, number: at + 1 },
      printer: 'Workshop printer', printed_at: `2026-12-${day}T16:20:00Z`, notes,
    });
  }
  await page.reload();
  await button(page, 'Good in 3 tries').click();
  await expect(dialog(page).getByText('All the others are the same.')).toHaveCount(2);
  await album.take(page, 'tries', await around(dialog(page)));
}

/** What is left to do for two of them, on screen and on paper. */
async function takeSheet(album: Album, page: Page, id: string): Promise<void> {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(`${ADDRESS}/projects/${id}/sheet`);
  await button(page, 'One object more').click();
  // The journal ticked the first one.
  await page.getByRole('checkbox', { name: 'Print 2 of arm.gcode' }).click();
  await page.getByRole('checkbox', { name: '6 x M3 x 12 screw' }).click();
  await expect(page.getByRole('checkbox', { checked: true })).toHaveCount(3);
  // Both themes, for the README.
  for (const theme of ['dark', 'light'] as const) {
    await page.emulateMedia({ colorScheme: theme });
    await album.take(page, theme === 'dark' ? 'sheet-dark' : 'sheet', await downTo(page.getByText('On paper, screws')));
  }

  // What the browser would send to the printer, on a page of A4.
  await page.evaluate(() => (window.print = () => undefined));
  await button(page, 'Print the sheet').click();
  await expect(page.locator('.printed')).toBeAttached();
  await page.setViewportSize({ width: 794, height: 1123 });
  await page.emulateMedia({ media: 'print' });
  await album.take(page, 'sheet-paper');
  await page.emulateMedia({ media: 'screen' });
}

test('the pictures of the documentation', async ({ browser }) => {
  const album = await Album.open(browser);
  const context = await browser.newContext({ colorScheme: 'light' });
  await publish(context);
  const page = await context.newPage();
  await page.clock.setFixedTime(NOW);

  // The first page, then the account of the owner.
  await page.goto(`${ADDRESS}/`);
  await page.waitForURL('**/setup');
  await album.take(page, 'setup');
  const api = new Api();
  await settle(api, context, ADDRESS);

  // The examples are folders that wait to be imported.
  await page.setViewportSize({ width: 1060, height: 1000 });
  await page.goto(`${ADDRESS}/settings/import`);
  await expect(page.getByText('camera-mount')).toBeVisible();
  await album.take(page, 'import', await downTo(page.getByRole('listitem').filter({ hasText: 'home-server-case' })));
  const projects = await fill(api, page, ADDRESS);
  const camera = projects.get('Camera mount');
  if (!camera) throw new Error('no camera mount');
  const mount = `${ADDRESS}/projects/${camera.id}`;
  const arm = camera.files.find((one) => one.name === 'arm.stl');

  await furnish(api, projects);

  // What one sees every day.
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto(`${ADDRESS}/projects`);
  await album.take(page, 'library');
  await page.setViewportSize({ width: 1360, height: 1042 });
  await page.goto(`${mount}?file=${arm?.id}`);
  await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
  await album.take(page, 'project');
  // Both themes, for the README.
  for (const theme of ['dark', 'light'] as const) {
    await page.emulateMedia({ colorScheme: theme });
    await page.goto(`${mount}?file=${arm?.id}`);
    await page.getByRole('radio', { name: 'Compared with v2' }).first().check();
    await expect(page.getByText('Removed')).toBeVisible();
    await album.take(page, theme === 'dark' ? 'comparison-dark' : 'comparison');
  }
  await page.setViewportSize({ width: 1280, height: 1190 });
  await page.goto(`${ADDRESS}/`);
  await expect(page.getByText('To write down?')).toBeVisible();
  await album.take(page, 'home');
  await page.setViewportSize({ width: 1280, height: 920 });
  await page.goto(`${ADDRESS}/filament`);
  await expect(page.getByRole('heading', { name: 'Shelf 1' })).toBeVisible();
  await album.take(page, 'filament');
  await page.goto(`${mount}?file=${camera.files.find((one) => one.name === 'arm.gcode')?.id}`);
  await expect(button(page, 'See the details')).toBeVisible();
  await album.take(page, 'sliced-file');
  await button(page, 'See the details').click();
  await album.take(page, 'cost', await around(dialog(page)));
  await page.keyboard.press('Escape');
  await button(page, 'See all the settings').click();
  await album.take(page, 'print-settings', await around(dialog(page)));
  await page.keyboard.press('Escape');

  await button(page, 'Print again').click();
  await expect(dialog(page).getByText('Enough is left')).toBeVisible();
  await album.take(page, 'print-again', await around(dialog(page)));
  await page.keyboard.press('Escape');
  await button(page, 'Project actions').click();
  await page.getByRole('menuitem', { name: 'Print a label' }).click();
  await expect(dialog(page).getByText('The code leads to')).toBeVisible();
  await album.take(page, 'label', await around(dialog(page)));
  await page.keyboard.press('Escape');

  // What is to be printed, then nothing any more: the other pictures do not speak of it.
  const wanted = [['Camera mount', 'arm.gcode', 3], ['Feeder gear', 'gear.gcode', 1], ['Wall hook', 'hook.stl', 2]] as const;
  for (const [title, name, copies] of wanted) {
    const project = projects.get(title);
    const version = { file_id: project?.files.find((one) => one.name === name)?.id, number: 1 };
    await api.call('POST', `/projects/${project?.id}/planned`, { version, copies });
  }
  await page.goto(`${ADDRESS}/prints/planned`);
  await expect(page.getByText('Filament for the whole list')).toBeVisible();
  await expect(page.getByText(/enough is left/i).first()).toBeVisible();
  await album.take(page, 'planned', await downTo(page.locator('.room')));
  for (const { id, project_id } of await api.call<{ id: string; project_id: string }[]>('GET', '/planned')) {
    await api.call('DELETE', `/projects/${project_id}/planned/${id}`);
  }

  // Windows.
  await page.goto(`${mount}?file=${arm?.id}`);
  await button(page, 'Add a version').click();
  const next = { name: 'arm_v4_final.stl', mimeType: 'model/stl', buffer: Buffer.alloc(241_084) };
  await dialog(page).getByLabel('Choose', { exact: true }).setInputFiles(next);
  await dialog(page).getByLabel('Comment').fill('A notch for the cable.');
  await album.take(page, 'add-version', await around(dialog(page)));
  await page.keyboard.press('Escape');
  await page.goto(`${mount}?file=${camera.files.find((one) => one.name === 'arm.gcode')?.id}`);
  await button(page, 'Write a print down').first().click();
  await expect(dialog(page).getByLabel('Grams')).toHaveValue(/\d/);
  await dialog(page).getByLabel('Remarks').fill('Brim of 5 mm: the corners stay flat.');
  await album.take(page, 'print', await around(dialog(page)));
  await button(dialog(page), /^Spool 1/).click();
  await album.take(page, 'spools', await around(page.getByRole('dialog', { name: 'Spool 1' })));
  await page.goto(`${ADDRESS}/settings/server?allow=sharing`);
  await dialog(page).getByLabel('Who to contact (optional)').fill('Alex, alex@example.com');
  await album.take(page, 'allow-sharing', await around(dialog(page)));
  await button(dialog(page), 'Allow sharing').click();
  await expect(dialog(page)).toBeHidden();
  await page.goto(`${mount}?file=${arm?.id}`);
  await button(page, 'Share').click();
  await album.take(page, 'share', await around(dialog(page)));
  await button(dialog(page), 'Create the link').click();
  const field = dialog(page).getByLabel('Your link, shown only now');
  const link = await field.inputValue();
  // The same secret in every picture.
  await field.evaluate((input: HTMLTextAreaElement, text) => (input.value = text), `${ADDRESS}/s/Qm4tN7xVbR2kLw9sYc6HfJd8ZpA3uEgT5oXiWn1vKrM`);
  await album.take(page, 'link', await around(dialog(page)));

  // What the whole mount takes: its two parts, and what is not printed. The assembly is only there to be looked at.
  const whole = camera.files.find((one) => one.name === 'assembly.3mf');
  await api.call('PATCH', `/projects/${camera.id}/files/${whole?.id}`, { quantity: 0 });
  const { articles } = await api.call<{ articles: { id: string; name: string }[] }>('GET', '/articles');
  const taken = Object.entries({ 'M3 x 12 screw': 3, 'M3 x 5.7 threaded insert': 3, 'M5 x 25 screw': 2 });
  await api.call('POST', `/projects/${camera.id}/articles`, taken.map(([name, quantity]) => (
    { article_id: articles.find((one) => one.name === name)?.id, quantity }
  )));
  await page.goto(mount);
  const parts = page.getByRole('region', { name: 'Parts list' });
  await expect(parts.getByText('M5 x 25 screw')).toBeVisible();
  await parts.scrollIntoViewIfNeeded();
  await album.take(page, 'complete', await around(parts, 24));
  await button(parts, 'Change: arm.gcode').click();
  await expect(dialog(page).getByRole('radio').first()).toBeVisible();
  await album.take(page, 'complete-part', await around(dialog(page)));
  await takeSheet(album, page, camera.id);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`${ADDRESS}/projects/articles`);
  await page.getByRole('main').getByRole('button', { name: 'M3 x 12 screw' }).click();
  await expect(page.getByRole('complementary', { name: 'Chosen item' })).toContainText('Used in 3 projects');
  await album.take(page, 'supplies');
  await button(page.getByRole('main'), 'New item').click();
  await dialog(page).getByText('Standoffs', { exact: true }).click();
  await dialog(page).getByLabel('Size').fill('M2.5 x 11');
  await album.take(page, 'supply-new', await around(dialog(page)));
  await page.keyboard.press('Escape');

  // Settings.
  await api.call('POST', '/library/check');
  await expect.poll(async () => (await api.call<{ last: object | null }>('GET', '/library/check')).last, { timeout: 30_000 }).not.toBeNull();
  const { settings } = await api.call<{ settings: object }>('GET', '/settings');
  await api.call('PUT', '/settings', { ...settings, public_address: ADDRESS, trusted_proxies: ['172.18.0.0/16'] });
  // Never the disks of whoever takes the pictures.
  const GB = 1e9;
  const disks = {
    data: { used: 1.2 * GB, free: 45 * GB, total: 120 * GB, low: false },
    library: { used: 38 * GB, free: 1200 * GB, total: 4000 * GB, low: false },
    same_disk: false,
  };
  await page.route('**/api/v1/settings/storage', (route) => route.fulfill({ json: disks }));
  for (const name of ['integrations', 'people', 'printers', 'backup', 'server'] as const) {
    await page.setViewportSize({ width: 1060, height: name === 'server' ? 1280 : 1000 });
    await page.goto(`${ADDRESS}/settings/${name}`);
    await expect(page.locator('.sections h2').first()).toBeVisible();
    if (name === 'server') await expect(page.getByText('1.2 TB left')).toBeVisible();
    await album.take(page, `settings-${name}`, await downTo(page.locator('.settings')));
  }

  // Tall enough for the whole window, down to its button.
  await page.setViewportSize({ width: 1280, height: 1160 });
  await page.goto(`${ADDRESS}/settings/integrations`);
  await button(page, 'Set up: Cost').click();
  await expect(dialog(page).locator('dl')).toBeVisible();
  await expect(dialog(page).getByLabel('ASA')).toBeVisible();
  await album.take(page, 'cost-settings', await around(dialog(page)));
  await page.setViewportSize({ width: 1280, height: 1000 });
  await page.goto(`${ADDRESS}/settings/printers`);
  await button(page, 'Set up: Workshop printer').click();
  await expect(dialog(page).locator('dl')).toBeVisible();
  await album.take(page, 'printer-costs', await around(dialog(page)));

  // Files that nobody sorted yet: a version that changed a little, one that is new, and one that is there already.
  const example = (path: string) => readFileSync(join(ROOT, 'docs/examples/library', path));
  const changed = example('camera-mount/arm.stl/v003_arm.stl');
  changed.write('changed', 0, 'latin1');
  const box = example('drawer-tray/tray.stl/v001_tray.stl');
  box.write('changed', 0, 'latin1');
  const files = { 'hook.stl': example('wall-hook/hook.stl/v001_hook.stl'), 'screw_box.stl': box, 'arm_v4.stl': changed };
  // Wide enough for a file and its place on one line.
  await page.setViewportSize({ width: 1680, height: 1400 });
  await page.goto(`${ADDRESS}/`);
  await expect(button(page, 'Add files')).toBeVisible();
  await page.locator('input[type="file"]').setInputFiles(
    Object.entries(files).map(([name, buffer]) => ({ name, mimeType: 'model/stl', buffer })),
  );
  const toSort = page.locator('section').filter({ has: page.getByRole('heading', { name: 'To sort' }) });
  await expect(toSort.getByRole('listitem').locator('img')).toHaveCount(3);
  sql("UPDATE waiting_files SET created_at = '2026-12-22 14:20:00'");
  await page.goto(`${ADDRESS}/`);
  await expect(toSort.getByRole('listitem').locator('img')).toHaveCount(3);
  await album.take(page, 'to-sort', await around(toSort, 24));
  for (const { id } of await api.call<{ id: string }[]>('GET', '/waiting')) await api.call('DELETE', `/waiting/${id}`);

  // A visitor, on a computer and on a phone, then the owner on a phone.
  const visitor = await browser.newContext({ viewport: { width: 1280, height: 800 }, colorScheme: 'light' });
  await publish(visitor);
  const visit = await visitor.newPage();
  await visit.goto(link);
  await expect(visit.locator('canvas')).toBeVisible();
  await album.take(visit, 'visitor');
  const phone = await browser.newContext({
    viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, colorScheme: 'light', storageState: await context.storageState(),
  });
  await publish(phone);
  const small = await phone.newPage();
  await small.clock.setFixedTime(NOW);
  await small.goto(`${ADDRESS}/`);
  await expect(small.getByText('To write down?')).toBeVisible();
  await album.take(small, 'phone-home');
  await small.goto(`${mount}?file=${arm?.id}`);
  await expect(small.locator('canvas')).toBeVisible();
  await album.take(small, 'phone-project');
  await small.goto(`${ADDRESS}/projects`);
  await album.take(small, 'phone-library');
  await small.route('**/api/v1/health', (route) => route.abort());
  await small.evaluate(() => window.dispatchEvent(new Event('offline')));
  await expect(small.getByRole('heading', { name: 'Offline' })).toBeVisible();
  await album.take(small, 'phone-offline');

  await takeBanners(album, page, ADDRESS);
  // The last ones: their projects would be in the other pictures.
  await takePlate(album, page, api);
  await takeYear(album, page, api);
  await takeTries(album, page, api);
});
