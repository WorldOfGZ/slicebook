import { createHash } from 'node:crypto';
import { createServer, request } from 'node:http';
import type { AddressInfo } from 'node:net';

import type { Page } from '@playwright/test';

import { createProject, expect, OWNER, OWNER_STATE, signIn, test } from './fixtures';

test.use({ storageState: OWNER_STATE });

const WIDTHS = [320, 390, 844, 1024, 1440, 2560];
const cube = (words: string) => Buffer.from(`solid ${words}\nendsolid ${words}\n`.repeat(2000));

async function newProject(page: Page, title: string): Promise<string> {
  await createProject(page, title);
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible();
  return new URL(page.url()).pathname;
}

/** The button moves when the object above it cannot be drawn: a click may then fall next to it. */
async function openWindow(page: Page, button: string): Promise<void> {
  await expect(async () => {
    await page.getByRole('button', { name: button }).first().click({ timeout: 2_000 });
    await expect(page.getByRole('dialog')).toBeVisible({ timeout: 2_000 });
  }).toPass({ timeout: 20_000 });
}

async function send(page: Page, button: string, comment: string, name: string, buffer: Buffer) {
  await openWindow(page, button);
  const files = { name, mimeType: 'application/octet-stream', buffer };
  await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles(files);
  await page.getByLabel('Comment').fill(comment);
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
}

async function fitsEveryWidth(page: Page): Promise<void> {
  const before = page.viewportSize();
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 800 });
    const extra = () =>
      page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(await extra(), `${width} px`).toBe(0);
  }
  if (before) await page.setViewportSize(before);
}

test('a file keeps all its versions', async ({ page, isMobile, checkAccessibility }) => {
  await newProject(page, `Camera mount ${Date.now()}`);
  await send(page, 'Add files', 'First try', 'arm.stl', cube('first'));
  await send(page, 'Add a version', 'Stronger', 'arm final.stl', cube('second'));
  await expect(page.getByRole('heading', { name: 'arm.stl, v2' })).toBeVisible();
  await expect(page.getByText(createHash('sha256').update(cube('second')).digest('hex'))).toBeVisible();

  await page.getByRole('button', { name: /^Version 1/ }).click();
  const download = page.waitForEvent('download');
  // On a computer, it is one of the ways to open the file. A phone has no slicer.
  if (isMobile) await page.getByRole('link', { name: 'Download' }).click();
  else {
    await page.getByRole('button', { name: 'Other ways to open arm.stl' }).click();
    // A menu belongs to its button, not to a part of the page.
    await checkAccessibility('region');
    await page.getByRole('menuitem', { name: 'Download' }).click();
  }
  const file = await download;
  expect(file.suggestedFilename()).toBe('v001_arm.stl');
  const here = page.url();
  const chunks: Buffer[] = [];
  for await (const chunk of await file.createReadStream()) chunks.push(chunk as Buffer);
  expect(Buffer.concat(chunks).equals(cube('first'))).toBe(true);

  // The browser would show the answer of the server in the place of the page.
  const json = { code: 'file_missing', message: 'gone', fields: [] };
  await page.route('**/versions/1/content', (route) => route.fulfill({ status: 404, json }));
  if (isMobile) await page.getByRole('link', { name: 'Download' }).click();
  else {
    await page.getByRole('button', { name: 'Other ways to open arm.stl' }).click();
    await page.getByRole('menuitem', { name: 'Download' }).click();
  }
  await expect(page.getByRole('alert')).toContainText('This file is not in the library any more.');
  expect(page.url()).toBe(here);
  await checkAccessibility();
  await page.unroute('**/versions/1/content');

  await page.getByRole('button', { name: 'Actions on arm.stl' }).click();
  await page.getByRole('menuitem', { name: 'Restore this version' }).click();
  await expect(page.getByRole('heading', { name: 'arm.stl, v3' })).toBeVisible();
  await expect(page.getByText('same as v1')).toBeVisible();
  await checkAccessibility();
  await fitsEveryWidth(page);

  // The last one is the good one, until someone says otherwise.
  await expect(page.getByText('For now, it is this one, because it is the last.')).toBeVisible();
  const good = page.getByRole('checkbox', { name: 'The good version' });
  await page.getByRole('button', { name: /^Version 2/ }).click();
  await good.click();
  await expect(good).toBeChecked();
  await expect(page.getByText('The one to share and to print.')).toBeVisible();
  await checkAccessibility();
  await fitsEveryWidth(page);
  // It opens first, and a new one does not take its place.
  await page.reload();
  await expect(page.getByRole('heading', { name: 'arm.stl, v2' })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Version 2 The good version/ })).toBeVisible();
  await send(page, 'Add a version', 'Only to see', 'arm.stl', cube('third'));
  await expect(page.getByRole('heading', { name: 'arm.stl, v4' })).toBeVisible();
  await expect(good).not.toBeChecked();
  await expect(page.getByText('For now, it is v2.')).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'arm.stl, v2' })).toBeVisible();
});

test('a slicer fetches a file without being signed in', async ({ page, isMobile, checkAccessibility }) => {
  await newProject(page, `Hook ${Date.now()}`);
  await send(page, 'Add files', 'First try', 'crochet \u00e9t\u00e9.stl', cube('hook'));
  const start = page.getByRole('button', { name: 'Open in a slicer' });
  if (isMobile) {
    await expect(page.getByRole('link', { name: 'Download' })).toBeVisible();
    await expect(start).toHaveCount(0);
    return;
  }
  // There is no slicer here: what the page asks the computer to open is read instead.
  await page.evaluate(() => {
    document.addEventListener('click', (event) => {
      const link = (event.target as Element).closest('a')?.href ?? '';
      if (/^(https?|blob):/.test(link) || !link) return;
      event.preventDefault();
      document.body.dataset.opened = link;
    });
  });
  await start.click();
  const dialog = page.getByRole('dialog', { name: 'My slicers' });
  await dialog.getByRole('switch', { name: 'Snapmaker Orca' }).click();
  await checkAccessibility();
  await dialog.getByRole('button', { name: 'Open in Snapmaker Orca' }).click();
  await expect(page.getByText('Sent to Snapmaker Orca.')).toBeVisible();
  await checkAccessibility();
  const link = await page.evaluate(() => document.body.dataset.opened ?? '');
  expect(link).toMatch(/^snapmaker-orca:\/\/open\?file=http/);

  const address = decodeURIComponent(link.split('file=')[1] ?? '');
  // Only under /s/, which a proxy with its own sign-in lets through.
  expect(new URL(address).pathname).toMatch(/^\/s\/open\/[\w-]+\/v001_crochet_ete\.stl$/);
  const given = await fetch(address);
  expect(given.headers.get('content-disposition')).toBe('attachment; filename="v001_crochet_ete.stl"');
  expect(Buffer.from(await given.arrayBuffer()).equals(cube('hook'))).toBe(true);
  await fitsEveryWidth(page);

  // This browser remembers.
  await page.reload();
  await expect(page.getByRole('button', { name: 'Open in Snapmaker Orca' })).toBeVisible();
});

test('files are dropped on the page, whatever their names', async ({ page, checkAccessibility }) => {
  const title = `Game ${Date.now()}`;
  await newProject(page, title);
  const names = Array.from({ length: 2 }, (_, i) => `Four_in_Orbit_${i}_back_grid_with_a_very_long_name.stl`);
  // What the browser tells the page while someone holds files over it, then lets them go.
  await page.evaluate((all) => {
    const dataTransfer = new DataTransfer();
    for (const name of all) dataTransfer.items.add(new File([`solid ${name}\nendsolid`], name));
    for (const type of ['dragover', 'drop']) {
      document.body.dispatchEvent(new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer }));
    }
  }, names);
  await expect(page.getByRole('dialog').getByRole('listitem')).toHaveCount(2);
  await checkAccessibility();
  // The bar of a long window has no track, so its corners stay round.
  await page.setViewportSize({ width: 1440, height: 300 });
  const track = await page.getByRole('dialog').evaluate((one) => {
    const { backgroundColor, marginTop } = getComputedStyle(one, '::-webkit-scrollbar-track');
    return { long: one.scrollHeight > one.clientHeight, backgroundColor, marginTop };
  });
  expect(track).toEqual({ long: true, backgroundColor: 'rgba(0, 0, 0, 0)', marginTop: '16px' });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByRole('dialog')).toBeHidden({ timeout: 20_000 });

  // As many as a real project has, without filling the home page of the other tests.
  await page.route(/\/api\/v1\/projects\/[^/]+$/, async (route) => {
    const response = await route.fetch();
    const project = await response.json();
    const more = Array.from({ length: 10 }, (_, i) => ({
      ...project.files[0], id: `more-${i}`, name: `Four_in_Orbit_${i + 2}_back_grid_with_a_very_long_name.stl`,
      role: i ? 'mesh' : 'sliced',
      versions: project.files[0].versions.map((version: object) => ({
        ...version, sources: i ? [] : [{ file_id: project.files[0].id, number: 1 }],
      })),
    }));
    project.files.push(...more);
    await route.fulfill({ response, json: project });
  });
  await page.reload();
  const files = page.getByRole('region', { name: 'Files of the project' });
  await expect(files.getByRole('heading', { name: '12 files' })).toBeVisible();
  await checkAccessibility();
  await fitsEveryWidth(page);
  // However many there are, the list leaves the versions in sight.
  await page.setViewportSize({ width: 1440, height: 900 });
  expect((await files.getByRole('list').boundingBox())?.height).toBeLessThan(400);
  await page.setViewportSize({ width: 390, height: 844 });
  await files.getByLabel('Files shown').selectOption('Sliced file (1)');
  await expect(files.getByRole('listitem')).toHaveCount(1);
  await expect(files.getByRole('heading', { name: '12 files' })).toBeVisible();
  // The long name of what it was made from leaves the button that changes it in sight.
  await files.getByRole('listitem').getByRole('button').first().click();
  const origin = page.locator('dl > div', { hasText: 'Made from' });
  await expect(origin.getByRole('button', { name: 'Change' })).toBeVisible();
  for (const width of [390, 1440]) {
    await page.setViewportSize({ width, height: 844 });
    expect(await origin.locator('dd').evaluate((frame) => frame.scrollWidth - frame.clientWidth)).toBe(0);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await files.getByLabel('Files shown').selectOption('All');
  await expect(files.getByRole('listitem')).toHaveCount(5);
  await files.getByRole('button', { name: 'Show all 12 files' }).click();
  await files.getByRole('button', { name: /^Four.*_11_back/ }).click();
  await expect(page.getByRole('heading', { name: /_11_back.*, v1/ })).toBeInViewport();

  await files.getByRole('button', { name: /^Four.*_1_back/ }).click();
  await files.getByRole('button', { name: /^Change or delete Four_in_Orbit_1_/ }).click();
  await page.getByRole('menuitem', { name: 'Delete the file' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(files.getByRole('heading', { name: '11 files' })).toBeVisible();
  // The other tests send files at the same moment, and the home page only has the last ones.
  await page.route('**/api/v1/recent-files*', async (route) => {
    const response = await route.fetch();
    const recent = await response.json();
    await route.fulfill({ response, json: recent.map((one: object) => ({ ...one, name: names[0] })) });
  });
  for (const path of ['/', '/projects', '/search?q=orbit', '/trash']) {
    await page.goto(path);
    await expect(page.getByText(path === '/projects' ? title : /Four_in_Orbit/).first()).toBeVisible();
    await fitsEveryWidth(page);
  }
});

test('a project says what it takes, documents included', async ({ page, checkAccessibility }) => {
  const title = `Heavy ${Date.now()}`;
  await newProject(page, title);
  await send(page, 'Add files', 'First try', 'heavy.stl', cube('heavy'));
  await send(page, 'Add files', '', 'manual.pdf', Buffer.from('%PDF-1.7 '.repeat(1000)));
  const files = page.getByRole('region', { name: 'Files of the project' });
  await files.getByRole('button', { name: /kB: Room that the project takes/ }).click();
  const parts = page.getByRole('dialog', { name: 'Room that the project takes' });
  await expect(parts.getByText('Documents and others')).toBeVisible();
  await expect(parts.locator('dl > div', { hasText: 'Documents and others' })).toContainText('9\u00a0kB');
  await checkAccessibility();
  await fitsEveryWidth(page);
  await page.keyboard.press('Escape');
  await expect(parts).toBeHidden();

  await page.goto('/projects');
  await page.getByLabel('Order', { exact: true }).selectOption('Largest first');
  await expect(page.getByRole('link', { name: new RegExp(`${title}.*2 files, .*kB, in progress`) })).toBeVisible();
  await fitsEveryWidth(page);

  // An administrator sees what is left for the next ones.
  await page.goto('/settings/server');
  await expect(page.getByText(/B taken, .*B left of/).first()).toBeVisible();
  await checkAccessibility();
  await fitsEveryWidth(page);
});

test('a new version may come with another name', async ({ page, checkAccessibility }) => {
  await newProject(page, `Hook ${Date.now()}`);
  await send(page, 'Add files', 'First try', 'hook.stl', cube('first'));
  await expect(page.getByRole('heading', { name: 'hook.stl, v1' })).toBeVisible();
  await openWindow(page, 'Add files');
  const files = ['hook_v2.stl', 'hook plate.stl'].map((name) => ({ name, mimeType: 'model/stl', buffer: cube(name) }));
  await page.getByRole('dialog').getByLabel('Choose').first().setInputFiles(files);
  await expect(page.getByLabel('What becomes of hook_v2.stl')).toHaveValue(/.+/);
  await expect(page.getByLabel('What becomes of hook plate.stl')).toHaveValue('');
  await checkAccessibility();
  await fitsEveryWidth(page);
  await page.getByLabel('What becomes of hook plate.stl').selectOption('New version of hook.stl');
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByRole('heading', { name: 'hook.stl, v3' })).toBeVisible();
  await expect(page.getByRole('heading', { name: '1 file' })).toBeVisible();
  await expect(page.getByText('hook_v2.stl')).toBeVisible();
});

test('a photo that stands upright shows the part that was chosen', async ({ page, checkAccessibility }) => {
  await newProject(page, `Statue ${Date.now()}`);
  // Red at the top, blue under it.
  const drawn = await page.evaluate(() => {
    const canvas = Object.assign(document.createElement('canvas'), { width: 300, height: 400 });
    const context = canvas.getContext('2d');
    for (const [colour, from] of [['#cc0000', 0], ['#0000cc', 150]] as const) {
      if (context) context.fillStyle = colour;
      context?.fillRect(0, from, 300, 400);
    }
    return canvas.toDataURL('image/png').split(',')[1] ?? '';
  });
  const input = page.locator('input[type="file"][accept="image/*"]');
  await input.setInputFiles({ name: 'statue.png', mimeType: 'image/png', buffer: Buffer.from(drawn, 'base64') });
  const small = page.getByRole('button', { name: 'Photo', exact: true }).locator('img');
  await expect(small).toHaveCSS('object-position', '50% 50%');

  await small.click();
  const dialog = page.getByRole('dialog', { name: 'Photo' });
  const frame = dialog.getByRole('slider', { name: 'What small pictures show' });
  await expect(frame).toHaveAttribute('aria-valuenow', '50');
  await checkAccessibility();
  await dialog.locator('img').evaluate((image: HTMLImageElement) => image.decode());
  await frame.scrollIntoViewIfNeeded();
  const place = async () => (await frame.boundingBox()) ?? { x: 0, y: 0, width: 0, height: 0 };
  const before = await place();
  expect(before.width / before.height).toBeCloseTo(4 / 3, 1);
  // The words come under the photo, however long the window is.
  const photo = await dialog.locator('img').boundingBox();
  const words = await dialog.getByText('Slide the frame').boundingBox();
  expect((photo?.y ?? 0) + (photo?.height ?? 0)).toBeLessThanOrEqual(words?.y ?? 0);
  // Up to the top of the photo, and further: it stops there.
  await page.mouse.move(before.x + before.width / 2, before.y + before.height / 2);
  await page.mouse.down();
  await page.mouse.move(before.x + before.width / 2, before.y - before.height, { steps: 5 });
  await page.mouse.up();
  await expect(frame).toHaveAttribute('aria-valuenow', '0');
  const after = await place();
  expect(after.y).toBeLessThan(before.y - 10);
  await frame.press('ArrowDown');
  await expect(frame).toHaveAttribute('aria-valuenow', '2');
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(dialog).toBeHidden();
  await expect(small).toHaveCSS('object-position', '2% 2%');

  const path = new URL(page.url()).pathname;
  await page.goto('/projects');
  await expect(page.locator(`li:has(a[href="${path}"]) img`).first()).toHaveCSS('object-position', '2% 2%');
});

test('a photo does not say where it was taken', async ({ page }) => {
  const path = await newProject(page, `Shelf ${Date.now()}`);
  const drawn = await page.evaluate(() => {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 400;
    return canvas.toDataURL('image/jpeg').split(',')[1] ?? '';
  });
  // What a phone adds after the first two bytes.
  const secret = Buffer.from('Exif\0\0GPS 48.8566 N 2.3522 E');
  const size = Buffer.alloc(2);
  size.writeUInt16BE(secret.length + 2);
  const jpeg = Buffer.from(drawn, 'base64');
  const photo = Buffer.concat([
    jpeg.subarray(0, 2), Buffer.from([0xff, 0xe1]), size, secret, jpeg.subarray(2),
  ]);

  const sent: Buffer[] = [];
  page.on('request', (request) => {
    if (request.method() === 'PUT') sent.push(request.postDataBuffer() ?? Buffer.alloc(0));
  });
  const input = page.locator('input[accept="image/*"]');
  await input.setInputFiles({ name: 'IMG_20261221.jpg', mimeType: 'image/jpeg', buffer: photo });
  await expect(page.getByRole('img', { name: 'Photo' })).toBeVisible();
  // Not even to the server.
  expect(sent.length).toBeGreaterThan(0);
  expect(Buffer.concat(sent).includes('GPS')).toBe(false);

  const [kept] = (await (await page.request.get(`/api/v1${path}`)).json()).photos;
  const content = await page.request.get(`/api/v1${path}/photos/${kept.id}/content`);
  expect(content.ok()).toBe(true);
  expect((await content.body()).includes('GPS')).toBe(false);
});

test.describe('behind a proxy with its own sign-in', () => {
  /** As Cloudflare Access or Authelia do once it has ended: every answer leads to another page. */
  let ended = false;
  test.use({
    // Another address is another browser for the page: it would end the session that the tests share.
    storageState: { cookies: [], origins: [] },
    baseURL: async ({ baseURL }, use) => {
      const { hostname, port } = new URL(baseURL ?? '');
      const proxy = createServer((asked, answer) => {
        if (ended && asked.url?.startsWith('/api/v1/')) {
          answer.writeHead(302, { location: '/sign-in-of-the-proxy' }).end();
          return;
        }
        // Always to the same server: only the path comes from who asks.
        const { url: path, method, headers } = asked;
        const onward = request({ hostname, port, path, method, headers }, (found) => {
          answer.writeHead(found.statusCode ?? 502, found.headers);
          found.pipe(answer);
        });
        // The browser went away, or the server did.
        onward.on('error', () => answer.destroy());
        asked.pipe(onward);
      });
      await new Promise<void>((ready) => proxy.listen(0, 'localhost', ready));
      await use(`http://localhost:${(proxy.address() as AddressInfo).port}`);
      proxy.close();
      proxy.closeAllConnections();
    },
  });

  test('nothing typed is lost when it ends', async ({ page, context, checkAccessibility }) => {
    await page.goto('/');
    await signIn(page, OWNER.username, OWNER.password);
    await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible();
    const path = await newProject(page, `Lamp ${Date.now()}`);
    const told = page.getByRole('dialog', { name: 'Your access has ended' });
    await page.getByRole('button', { name: 'New note' }).click();
    await page.getByLabel('Title').fill('Assembly');
    await page.getByLabel('Text', { exact: true }).fill('Glue it');
    ended = true;
    await page.getByRole('button', { name: 'Save' }).click();
    await expect(told).toContainText('What you typed stays here');
    await checkAccessibility();
    const opened = context.waitForEvent('page');
    await told.getByRole('link', { name: 'Sign in again' }).click();
    const other = await opened;
    ended = false;
    await other.close();
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await expect(told).toBeHidden();
    await page.getByRole('button', { name: 'Save' }).click();
    await expect(page.getByRole('heading', { name: 'Assembly' })).toBeVisible();

    // Nothing is being typed: the page is loaded again.
    ended = true;
    await page.getByRole('link', { name: 'Projects' }).first().click();
    await expect(told).toBeVisible();
    ended = false;
    await told.getByRole('button', { name: 'Sign in again' }).click();
    await expect(told).toBeHidden();
    await expect(page.locator(`a[href="${path}"]`).first()).toBeVisible();
  });
});

test('notes and links live with the project, which can be deleted', async ({ page, browserName, checkAccessibility }) => {
  // The phone and the computer may start at the same instant.
  const title = `Drawer ${Date.now()} ${test.info().project.name}`;
  await newProject(page, title);
  await page.getByRole('button', { name: 'New note' }).click();
  await page.getByLabel('Title').fill('Assembly');
  const text = page.getByLabel('Text', { exact: true });
  await text.fill('Glue it well');
  await text.press('ControlOrMeta+Shift+ArrowLeft');
  await page.getByRole('button', { name: 'Bold' }).click();
  await expect(text).toHaveValue('Glue it **well**');
  // The browser undoes a button like anything that was typed.
  await text.press('ControlOrMeta+z');
  await expect(text).toHaveValue('Glue it well');
  // The page follows the device, which is an iPhone, and the browser the computer of the tests.
  await text.press(browserName === 'webkit' ? 'Meta+b' : 'ControlOrMeta+b');
  await text.press('ControlOrMeta+End');
  await text.press('Enter');
  await page.getByRole('button', { name: 'Numbered list' }).click();
  await text.pressSequentially('Drill');
  await text.press('Enter');
  await text.pressSequentially('Screw');
  await expect(text).toHaveValue('Glue it **well**\n1. Drill\n2. Screw');
  await checkAccessibility();
  await fitsEveryWidth(page);
  // Next to the text on a computer, in its place on a phone.
  const preview = page.getByRole('region', { name: 'Preview' });
  if ((page.viewportSize()?.width ?? 0) < 1024) await page.getByRole('button', { name: 'Preview' }).click();
  await expect(preview.locator('strong')).toHaveText('well');
  await expect(preview.getByRole('listitem')).toHaveText(['Drill', 'Screw']);
  await checkAccessibility();
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('heading', { name: 'Assembly' })).toBeVisible();

  await page.getByRole('button', { name: 'New link' }).click();
  await page.getByLabel('Address').fill('https://example.com/screw');
  await page.getByLabel('Title').fill('Screw');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('link', { name: 'Screw' })).toHaveAttribute('rel', /noreferrer/);

  await page.getByRole('button', { name: 'Project actions' }).click();
  // A menu opens after the page, outside its regions, as every menu of a browser does.
  await checkAccessibility('region');
  await page.getByRole('menuitem', { name: 'Delete the project' }).click();
  await page.getByRole('button', { name: 'Delete the project' }).click();
  await expect(page).toHaveURL('/projects');

  await page.getByRole('button', { name: 'Actions on projects' }).click();
  await expect(page.getByRole('menuitem', { name: 'Import folders' })).toBeVisible();
  await page.getByRole('menuitem', { name: 'Trash' }).click();
  await checkAccessibility();
  await fitsEveryWidth(page);
  await page.getByRole('button', { name: `Restore: ${title}` }).click();
  await expect(page.getByRole('heading', { name: 'Assembly' })).toBeVisible();
  await page.getByRole('link', { name: 'Projects' }).first().click();
  await expect(page.getByRole('heading', { name: 'Projects' })).toBeVisible();
  await checkAccessibility();
  await fitsEveryWidth(page);
});
