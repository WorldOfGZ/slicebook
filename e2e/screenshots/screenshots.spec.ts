import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { type BrowserContext, expect, type Locator, type Page, test } from '@playwright/test';

import { takeBanners } from './banner';
import { Api, HERE, inside, OWNER, pretend, ROOT, sql } from './instance';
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
  sql(...ORDER.map((title, at) => `UPDATE projects SET updated_at = '2026-12-${20 - at} 10:00:00' WHERE title = '${title}'`));
}

interface Project {
  id: string;
  title: string;
  files: { id: string; name: string; versions: { number: number }[] }[];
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
  await api.call('POST', '/setup', { ...OWNER, code: inside('python', '-m', 'slicebook', 'setup-code') });
  // The browser of the pictures gets the session from here: otherwise, it would look closed since.
  await api.call('POST', '/session', { ...OWNER, stay: true });
  const [name = '', value = ''] = api.cookie.split('=');
  await context.addCookies([{ name, value, url: ADDRESS, httpOnly: true, secure: true, sameSite: 'Lax' }]);
  await api.call('PUT', '/updates', { enabled: false });

  // The examples are folders that wait to be imported.
  await page.setViewportSize({ width: 1060, height: 1000 });
  await page.goto(`${ADDRESS}/settings/import`);
  await expect(page.getByText('camera-mount')).toBeVisible();
  await album.take(page, 'import', await downTo(page.getByRole('listitem').filter({ hasText: 'home-server-case' })));
  for (const one of await api.call<{ name: string; title: string }[]>('GET', '/imports')) {
    await api.call('POST', '/imports', { name: one.name, title: one.title, remove: false });
  }
  await expect
    .poll(async () => (await api.call<{ job: { state: string } }[]>('GET', '/imports')).map(({ job }) => job.state), { timeout: 60_000 })
    .toEqual(Array(8).fill('done'));

  // Pictures are drawn by the first browser that opens an object.
  const projects = new Map<string, Project>();
  for (const { id } of await api.call<{ id: string }[]>('GET', '/projects')) {
    const project = await api.call<Project>('GET', `/projects/${id}`);
    projects.set(project.title, project);
    for (const file of project.files.filter((one) => /\.(stl|3mf)$/.test(one.name))) {
      await page.goto(`${ADDRESS}/projects/${id}?file=${file.id}`);
      for (const { number } of file.versions.toReversed()) {
        const drawn = page.waitForResponse((one) => one.request().method() === 'PUT' && one.url().includes(`/versions/${number}/picture`));
        if (file.versions.length > 1) await page.getByRole('list', { name: `Versions of ${file.name}` }).getByRole('button', { name: `Version ${number}` }).click();
        await drawn;
      }
    }
  }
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
  await page.goto(`${mount}?file=${arm?.id}`);
  await button(page, 'Share').click();
  await album.take(page, 'share', await around(dialog(page)));
  await button(dialog(page), 'Create the link').click();
  const field = dialog(page).getByLabel('Your link, shown only now');
  const link = await field.inputValue();
  // The same secret in every picture.
  await field.evaluate((input: HTMLTextAreaElement, text) => (input.value = text), `${ADDRESS}/s/Qm4tN7xVbR2kLw9sYc6HfJd8ZpA3uEgT5oXiWn1vKrM`);
  await album.take(page, 'link', await around(dialog(page)));

  // What the whole mount takes: two arms, and what is not printed.
  const sliced = camera.files.find((one) => one.name === 'arm.gcode');
  await api.call('PATCH', `/projects/${camera.id}/files/${sliced?.id}`, { quantity: 2 });
  for (const [name, quantity, price] of [['M3 x 12 screw', 4, 0.06], ['M3 threaded insert', 4, 0.09], ['Ball head', 1, 7.5]]) {
    await api.call('POST', `/projects/${camera.id}/hardware`, { name, quantity, price });
  }
  await page.goto(mount);
  const complete = page.locator('section').filter({ has: page.getByRole('heading', { name: 'One complete object' }) });
  await expect(complete.getByText('Ball head')).toBeVisible();
  await complete.evaluate((section) => section.scrollIntoView({ block: 'center' }));
  await album.take(page, 'complete', await around(complete, 24));

  // Settings.
  await api.call('POST', '/library/check');
  await expect.poll(async () => (await api.call<{ last: object | null }>('GET', '/library/check')).last, { timeout: 30_000 }).not.toBeNull();
  const { settings } = await api.call<{ settings: object }>('GET', '/settings');
  await api.call('PUT', '/settings', { ...settings, public_address: ADDRESS, trusted_proxies: ['172.18.0.0/16'] });
  await page.setViewportSize({ width: 1060, height: 1000 });
  for (const name of ['integrations', 'people', 'printers', 'backup', 'server'] as const) {
    await page.goto(`${ADDRESS}/settings/${name}`);
    await expect(page.locator('.sections h2').first()).toBeVisible();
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

  const versions = `${ADDRESS}/api/v1/projects/${camera.id}/files/${arm?.id}/versions`;
  await takeBanners(album, page, ADDRESS, (number) => `${versions}/${number}/picture`);
});
