import { execFileSync } from 'node:child_process';
import { createHmac, randomInt } from 'node:crypto';

import AxeBuilder from '@axe-core/playwright';
import { type Browser, expect, type Page, test as base } from '@playwright/test';

/** The administrator that install.setup.ts creates, and their signed-in browser. */
export const OWNER = { username: 'owner', password: 'correct horse battery' };
export const OWNER_STATE = process.env.OWNER_STATE ?? 'test-results/owner.json';

/**
 * The tests send the same few files to one instance, again and again: answer that this is known, as
 * soon as the window says it.
 */
export const answerCopies = (page: Page) =>
  page.addLocatorHandler(page.getByRole('button', { name: 'Add anyway' }), (button) => button.click());

/**
 * Every test fails if its page reports an error (a content security policy violation shows up
 * there) or contacts another site.
 */
export const test = base.extend<{ watch: void; cutOff: boolean; copies: boolean; checkAccessibility: (...ignored: string[]) => Promise<void> }>({
  // Each test comes from its own address, given by a pretend proxy: the limit on attempts per
  // address then applies to a test, not to all of them together.
  extraHTTPHeaders: async ({}, use) => {
    const part = () => randomInt(1, 255);
    await use({ 'X-Forwarded-For': `10.${part()}.${part()}.${part()}` });
  },
  // Whether the test cuts the network: the browser then reports what it could not load.
  cutOff: [false, { option: true }],
  // Whether the test itself is about files that are there already.
  copies: [false, { option: true }],
  watch: [
    async ({ page, baseURL, browserName, cutOff, copies }, use) => {
      if (!copies) await answerCopies(page);
      const problems: string[] = [];
      page.on('pageerror', ({ message }) => {
        // When a page is left while it loads, WebKit calls what it gave up a failure.
        const left = browserName === 'webkit' && message.startsWith('Unable to preload CSS');
        if (!left) problems.push(`error: ${message}`);
      });
      page.on('console', (message) => {
        // The browser itself reports every refusal of the server, such as a wrong password.
        const expected = /status of 4\d\d/.test(message.text()) || (cutOff && message.text().startsWith('Failed to load resource'));
        if (message.type() === 'error' && !expected) problems.push(`console: ${message.text()}`);
      });
      page.on('request', (request) => {
        const url = request.url();
        const local = url.startsWith(baseURL ?? '') || /^(data|blob):/.test(url);
        if (!local) problems.push(`third party: ${url}`);
      });
      await use();
      expect(problems).toEqual([]);
    },
    { auto: true },
  ],
  checkAccessibility: async ({ page }, use) => {
    await use(async (...ignored) => {
      // A colour that is changing has the contrast of neither theme.
      await page.evaluate(() => Promise.allSettled(document.getAnimations().map(({ finished }) => finished)));
      const { violations } = await new AxeBuilder({ page }).disableRules(ignored).analyze();
      const summary = violations.map(({ id, nodes }) => `${id}: ${nodes[0]?.html}`);
      expect(summary).toEqual([]);
    });
  },
});

export { expect };

/** From a small phone to a wide screen, upright and sideways. */
const SCREENS = [
  [320, 640],
  [390, 844],
  [844, 390],
  [820, 1180],
  [1180, 820],
  [1366, 650],
  [1440, 900],
  [2560, 1080],
] as const;

/** Check a page seen before signing in: nothing overflows, and the object leaves the form alone. */
export async function fitsEveryScreen(page: Page): Promise<void> {
  const before = page.viewportSize();
  for (const [width, height] of SCREENS) {
    await page.setViewportSize({ width, height });
    const layout = await page.evaluate(() => {
      const box = (query: string) => document.querySelector(query)?.getBoundingClientRect();
      const [form, object] = [box('.form'), box('.object')];
      if (!form || !object) return undefined;
      const { scrollWidth, clientWidth, clientHeight } = document.documentElement;
      return {
        overflow: scrollWidth - clientWidth,
        apart: object.bottom <= form.top || object.left >= form.right,
        objectInSight: object.top >= 0 && object.bottom <= clientHeight,
      };
    });
    expect(layout, `${width} x ${height}`).toEqual({
      overflow: 0,
      apart: true,
      objectInSight: true,
    });
  }
  if (before) await page.setViewportSize(before);
}

/** Check that a page, and the window over it if there is one, never goes past the side of the screen. */
export async function fits(page: Page): Promise<void> {
  const before = page.viewportSize();
  for (const width of [320, 390, 844, 1024, 1440, 2560]) {
    await page.setViewportSize({ width, height: 800 });
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(extra, `${width} px`).toBe(0);
    const dialog = page.getByRole('dialog');
    if (await dialog.count()) expect(await dialog.last().evaluate((one) => one.scrollWidth - one.clientWidth), `window at ${width} px`).toBe(0);
  }
  if (before) await page.setViewportSize(before);
}

/** Fill the sign-in form and send it. */
export async function signIn(page: Page, username: string, password: string): Promise<void> {
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  await page.getByLabel('Username').fill(username);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
}

/** Create a project from the home page. With Enter: the button moves once the tags of the others are there. */
export async function createProject(page: Page, title: string): Promise<void> {
  await page.goto('/');
  await page.getByRole('button', { name: 'New project' }).first().click();
  await page.getByLabel('Title').fill(title);
  await page.getByLabel('Title').press('Enter');
  // The home page has a button to add files too.
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible();
}

/** Create a link with the button of the administrator, and read it. */
export async function readLink(owner: Page, label: RegExp): Promise<string> {
  const field = owner.getByLabel(label);
  await expect(field).toHaveValue(/#/);
  return field.inputValue();
}

/** Have the owner invite someone, and create that account in the browser of `page`. */
export async function join(browser: Browser, page: Page, password: string): Promise<string> {
  const owner = await browser.newContext({ storageState: OWNER_STATE });
  const people = await owner.newPage();
  await people.goto('/settings/people');
  await people.getByRole('button', { name: 'Invite someone' }).click();
  await people.getByRole('button', { name: 'Create link' }).click();
  const link = await readLink(people, /^Invitation link/);
  await owner.close();

  const username = `guest-${Date.now().toString(36)}${randomInt(1000)}`;
  await page.goto(link);
  await expect(page.getByRole('heading', { name: 'You are invited' })).toBeVisible();
  // The secret does not stay in the address bar nor in the history.
  expect(page.url()).not.toContain('#');
  await page.getByLabel('Username').fill(username);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Create my account' }).click();
  await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible();
  return username;
}

/** What an authenticator application shows (RFC 6238), `later` periods from now. */
export function totp(secret: string, later = 0): string {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const bits = [...secret].map((c) => alphabet.indexOf(c).toString(2).padStart(5, '0')).join('');
  const key = Buffer.from((bits.match(/.{8}/g) ?? []).map((byte) => parseInt(byte, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000) + later));
  const digest = createHmac('sha1', key).update(counter).digest();
  const offset = (digest.at(-1) ?? 0) & 15;
  const number = digest.readUInt32BE(offset) & 0x7fffffff;
  return String(number % 1_000_000).padStart(6, '0');
}

/** A box, as a binary STL. The first words of such a file often name its author. */
export function box(x: number, y: number, z: number, words = ''): Buffer {
  const faces = [
    [0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5],
  ];
  const triangles = faces.flatMap(([a = 0, b = 0, c = 0, d = 0]) => [[a, b, c], [a, c, d]]);
  const stl = Buffer.alloc(84 + triangles.length * 50);
  stl.write(words, 0, 80, 'latin1');
  stl.writeUInt32LE(triangles.length, 80);
  for (const [t, corners] of triangles.entries()) {
    for (const [c, corner] of corners.entries()) {
      const point = [corner & 1 ? x : 0, corner & 2 ? y : 0, corner & 4 ? z : 0];
      for (const [i, value] of point.entries()) {
        stl.writeFloatLE(value, 84 + t * 50 + 12 + c * 12 + i * 4);
      }
    }
  }
  return stl;
}

/** Run Python in the container of the tests, for what cannot be done from the interface. */
export function inside(script: string, ...values: string[]): string {
  const container = process.env.CONTAINER ?? 'slicebook-e2e';
  const command = ['exec', '-i', '-u', '1000:1000', container, 'python', '-', ...values];
  return execFileSync('docker', command, { input: script, encoding: 'utf8' });
}
