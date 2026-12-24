import type { Browser, Page } from '@playwright/test';

import { expect, join, test } from './fixtures';

const COMPUTERS = [1024, 1180, 1280, 1440, 1920, 2560];

const create = (page: Page, titles: string[]) =>
  page.evaluate(async (all) => {
    const { csrf_token } = await (await fetch('/api/v1/session')).json();
    for (const title of all) {
      const headers = { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf_token };
      const answer = await fetch('/api/v1/projects', { method: 'POST', headers, body: JSON.stringify({ title }) });
      if (!answer.ok) throw new Error(`${answer.status}`);
    }
  }, titles);

/** How the projects in progress stand, and what goes out of the page. */
const measure = (page: Page) =>
  page.evaluate(() => {
    const tiles = [...document.querySelectorAll('.active ul > li')].map((one) => one.getBoundingClientRect());
    const { scrollWidth, clientWidth } = document.documentElement;
    return { tiles: tiles.length, rows: new Set(tiles.map(({ top }) => Math.round(top))).size, extra: scrollWidth - clientWidth };
  });

/** Its width is what these tests are about. A phone would draw each pixel nine times, which is slow on a screen this wide. */
const COMPUTER = { locale: 'fr-FR', deviceScaleFactor: 1, isMobile: false, hasTouch: false };

test('the projects in progress have one line, on every computer', async ({ page, browser, baseURL }) => {
  await join(browser, page, 'five calm badgers');
  // The longest words of the two languages are the French ones.
  const context = await browser.newContext({ ...COMPUTER, baseURL, storageState: await page.context().storageState() });
  const french = await context.newPage();
  await french.goto('/');
  await create(french, ['Lampe', 'Vase', 'Support de camera']);

  const line = french.locator('.home > .active');
  await french.setViewportSize({ width: 1440, height: 900 });
  await french.reload();
  await expect(french.getByRole('heading', { name: 'En cours' })).toBeVisible();
  await create(french, ['Boite', 'Engrenage', 'Crochet']);
  await french.reload();
  await expect(french.getByRole('heading', { name: 'En cours' })).toBeVisible();
  expect((await line.boundingBox())?.width).toBeGreaterThan(1300);
  for (const width of COMPUTERS) {
    await french.setViewportSize({ width, height: 900 });
    expect(await measure(french), `${width} px`).toEqual({ tiles: 6, rows: 1, extra: 0 });
  }
  await context.close();
});

const AGO = '2026-12-20T18:00:00Z';
const names = ['arm', 'base', 'a_part_with_a_name_that_takes_more_than_one_line_of_a_column', 'cover', 'gear', 'knob'];
const PICTURE = { object: null, project_id: '00000000-0000-0000-0000-000000000001', project: 'Lamp' };
const FILES = names.map((name, at) => ({
  ...PICTURE, file_id: `f${at}`, name: `${name}.stl`, role: 'mesh', number: 1, sent_as: null, comment: '', created_at: AGO, cost: null,
}));
const PRINTS = names.map((name, at) => ({
  ...PICTURE, editable: true,
  print: {
    id: `p${at}`, result: 'success', printed_at: AGO, file_name: `${name}.gcode`, number: 1, plate: null, seconds: 8340, grams: 38,
    version: null, photos: [], spools: [], failed_pieces: [], lost: null, cause: null, notes: '', printer: 'U1', cost: null,
  },
}));
const PRINTER = { id: 'u1', name: 'Snapmaker U1', activity: 'printing', progress: 0.5, left: 3660, job: null, unknown: true, file: 'arm.gcode' };

/** The home page of someone who has files, prints and these printers at work, in French. */
async function busy(browser: Browser, page: Page, baseURL: string | undefined, printers: () => object[]): Promise<Page> {
  await join(browser, page, 'five calm badgers');
  const context = await browser.newContext({ ...COMPUTER, baseURL, storageState: await page.context().storageState() });
  const home = await context.newPage();
  await home.goto('/');
  await create(home, ['Lampe']);
  const answers: Record<string, () => unknown> = {
    'recent-files': () => FILES, prints: () => PRINTS, printers, offers: () => [], waiting: () => [],
  };
  for (const [path, answer] of Object.entries(answers)) {
    await home.route((url) => url.pathname === `/api/v1/${path}`, (route) => route.fulfill({ json: answer() }));
  }
  await home.route('**/api/v1/session', async (route) => {
    const response = await route.fetch();
    const known = await response.json();
    await route.fulfill({ response, json: { ...known, journal: 'used', features: [...known.features, 'printer_source'] } });
  });
  return home;
}
const stripOf = (home: Page) => home.getByRole('list', { name: 'Imprimantes au travail' });

test('the last prints and the last files are side by side, whatever is above them', async ({ page, browser, baseURL }) => {
  let printers = [PRINTER];
  const home = await busy(browser, page, baseURL, () => printers);
  const part = (name: string) => home.getByRole('region', { name });
  const top = async (name: string) => Math.round((await part(name).getByRole('heading').boundingBox())?.y ?? -1);
  const strip = stripOf(home);
  const above: Record<string, number> = {};
  for (const state of ['printing', 'idle']) {
    printers = state === 'idle' ? [{ ...PRINTER, activity: 'idle' }] : [PRINTER];
    await home.setViewportSize({ width: 1440, height: 900 });
    await home.goto('/');
    await expect(part('Derniers fichiers')).toBeVisible();
    await expect(strip).toHaveCount(state === 'idle' ? 0 : 1);
    for (const width of COMPUTERS) {
      await home.setViewportSize({ width, height: 900 });
      const level = await top('Dernières impressions');
      expect(await top('Derniers fichiers'), `${state}, ${width} px`).toBe(level);
      // Of this part of the page: the header has its own width.
      const beyond = await home.locator('.home').evaluate((one) => one.scrollWidth - one.clientWidth);
      expect(beyond, `${state}, ${width} px`).toBe(0);
      if (state === 'idle') continue;
      // A line of its own: between the projects and the two lists, as wide as both.
      const [line, projects, lists] = [await strip.boundingBox(), await home.locator('.active').boundingBox(), await home.locator('.lists').boundingBox()];
      expect(line?.y).toBeGreaterThan((projects?.y ?? 0) + (projects?.height ?? 0));
      expect((line?.y ?? 0) + (line?.height ?? 0)).toBeLessThan(level);
      expect(line?.width).toBe(lists?.width);
    }
    await home.setViewportSize({ width: 1440, height: 900 });
    above[state] = await top('Dernières impressions');
  }
  // Nothing is left of that line when it goes away.
  expect(above.idle).toBeLessThan(above.printing ?? 0);
  await home.context().close();
});

test('several printers at work share a line', async ({ page, browser, baseURL }) => {
  let printers: object[] = [];
  const home = await busy(browser, page, baseURL, () => printers);
  const one = stripOf(home).getByRole('listitem');
  // How many each line holds. Four never leave one alone on a second line.
  const expected: Record<number, Record<number, number[]>> = {
    2: { 1024: [2] },
    3: { 1440: [3] },
    4: { 1024: [2, 2], 1440: [2, 2], 1504: [4], 2560: [4] },
  };
  for (const [count, widths] of Object.entries(expected)) {
    printers = Array.from({ length: Number(count) }, (_, at) => ({ ...PRINTER, id: `u${at}`, name: `U${at}` }));
    await home.setViewportSize({ width: 1440, height: 900 });
    await home.goto('/');
    await expect(one).toHaveCount(Number(count));
    for (const [width, lines] of Object.entries(widths)) {
      await home.setViewportSize({ width: Number(width), height: 900 });
      const lefts = await one.evaluateAll((all) => all.map((each) => Math.round(each.getBoundingClientRect().left)));
      const starts = lefts.flatMap((left, at) => (left === lefts[0] ? [at] : []));
      expect(starts.map((start, at) => (starts[at + 1] ?? lefts.length) - start), `${count} printers, ${width} px`).toEqual(lines);
    }
  }
  await home.context().close();
});
