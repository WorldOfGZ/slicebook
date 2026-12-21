import { createHmac, randomInt } from 'node:crypto';

import AxeBuilder from '@axe-core/playwright';
import { type Browser, expect, type Page, test as base } from '@playwright/test';

/** The administrator that install.setup.ts creates, and their signed-in browser. */
export const OWNER = { username: 'owner', password: 'correct horse battery' };
export const OWNER_STATE = 'test-results/owner.json';

/**
 * Every test fails if its page reports an error (a content security policy violation shows up
 * there) or contacts another site.
 */
export const test = base.extend<{ watch: void; checkAccessibility: (...ignored: string[]) => Promise<void> }>({
  // Each test comes from its own address, given by a pretend proxy: the limit on attempts per
  // address then applies to a test, not to all of them together.
  extraHTTPHeaders: async ({}, use) => {
    const part = () => randomInt(1, 255);
    await use({ 'X-Forwarded-For': `10.${part()}.${part()}.${part()}` });
  },
  watch: [
    async ({ page, baseURL }, use) => {
      const problems: string[] = [];
      page.on('pageerror', (error) => problems.push(`error: ${error.message}`));
      page.on('console', (message) => {
        // The browser itself reports every refusal of the server, such as a wrong password.
        const expected = /status of 4\d\d/.test(message.text());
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

/** Fill the sign-in form and send it. */
export async function signIn(page: Page, username: string, password: string): Promise<void> {
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  await page.getByLabel('Username').fill(username);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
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
  await expect(page.getByRole('heading', { name: 'Projects' })).toBeVisible();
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
