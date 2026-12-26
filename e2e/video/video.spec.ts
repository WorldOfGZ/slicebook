import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { type Browser, expect, type Locator, type Page, test } from '@playwright/test';

import { Api, docker, CONTAINER, fill, HERE, pretend, type Project, ROOT, settle, sql } from '../screenshots/instance';
import { APP, DENSITY, Film, type Scene } from './film';
import { WORDS } from './words';

/** The part was printed in November 2026. */
const NOW = new Date('2027-06-14T09:30:00Z');
/** How long the application is there, in seconds. */
const LENGTH = 20.9;
const ORDER = Object.keys(WORDS.en.projects);

/** The examples, as someone who speaks this language would have written them. */
async function dress(api: Api, projects: Map<string, Project>, language: 'en' | 'fr'): Promise<void> {
  const words = WORDS[language];
  for (const [name, { title, tags, description }] of Object.entries(words.projects)) {
    await api.call('PATCH', `/projects/${projects.get(name)?.id}`, { title, tags, ...(description && { description }) });
  }
  const camera = projects.get('Camera mount');
  const arm = camera?.files.find((one) => one.name === 'arm.stl');
  for (const [at, comment] of words.comments.entries()) {
    await api.call('PATCH', `/projects/${camera?.id}/files/${arm?.id}/versions/${at + 1}`, { comment });
  }
  await api.call('PUT', `/projects/${camera?.id}/files/${arm?.id}/good`, { number: 3 });
  const quote = (text: string) => `'${text.replaceAll("'", "''")}'`;
  const other = WORDS[language === 'en' ? 'fr' : 'en'];
  sql(
    `UPDATE prints SET notes = ${quote(words.note)} WHERE result = 'success' AND file_name = 'arm.gcode'`,
    `UPDATE prints SET printer = ${quote(words.printer)}, spools = replace(spools, ${quote(other.used)}, ${quote(words.used)})`,
    `UPDATE file_versions SET details = replace(details, ${quote(other.printer)}, ${quote(words.printer)})`,
    ...ORDER.map((name, at) => `UPDATE projects SET updated_at = '2027-05-${20 - at} 10:00:00' WHERE id = ${quote(projects.get(name)?.id ?? '')}`),
  );
  docker('exec', '-u', '1000:1000', CONTAINER, 'python', '-c', 'import sys; open("/tmp/words.json", "w").write(sys.argv[1])', JSON.stringify(words.spools));
}

/** The examples that a film of before left there, in the language of that film. */
async function named(api: Api, known: Project[]): Promise<Map<string, Project>> {
  const names = Object.values(WORDS).flatMap(({ projects }) => Object.entries(projects));
  const whole = await Promise.all(known.map(({ id }) => api.call<Project>('GET', `/projects/${id}`)));
  return new Map(whole.map((one) => [names.find(([, { title }]) => title === one.title)?.[0] ?? '', one]));
}

const locale = (language: string) =>
  JSON.parse(readFileSync(join(ROOT, 'frontend', 'src', 'locales', `${language}.json`), 'utf8')) as Record<string, Record<string, string>>;

const between = (from: number, to: number, share: number) => from + (to - from) * share;
const slow = (x: number) => x * x * (3 - 2 * x);

async function shoot(browser: Browser, app: Page, language: 'en' | 'fr'): Promise<void> {
  const words = WORDS[language];
  const t = (path: string) => path.split('.').reduce<unknown>((all, key) => (all as Record<string, unknown>)[key], locale(language)) as string;
  const button = (where: Page | Locator, name: string) => where.getByRole('button', { name, exact: true });
  const film = await Film.open(browser, app, { name: `slicebook-${language}`, length: LENGTH, end: words.end });
  const ASIDE = 0.21;

  // It holds, then it does not.
  const turn = (share: number): Partial<Scene> => ({ turn: between(-16, -4, share), aside: between(0.24, 0.27, slow(share)), near: 0.92 });
  film.play(5.4, turn);
  film.shout(words.before);
  await film.run(2.1);
  await film.still('whole');
  film.play(3.3, (share) => ({ broken: share * 3.3 }));
  await film.run(0.5);
  film.shout('');
  await film.run(0.3);
  film.shout(words.broken);
  await film.run(2.2);
  await film.still('broken');

  // Where it was all along.
  await app.goto(`${HERE}/projects`);
  await film.turn(() => expect(app.getByRole('link', { name: words.projects['Camera mount']?.title })).toBeVisible());
  film.say(words.find);
  film.show(true);
  await film.run(0.9);
  film.clear();
  const search = app.getByRole('search').locator('input');
  await film.press(search, 0.9);
  await film.run(0.2);
  await film.look([APP.width * 0.72, 150], 1.45, 1.2);
  await film.type(words.search);
  const hit = app.getByRole('option', { name: words.projects['Camera mount']?.title });
  await film.turn(() => expect(hit).toBeVisible(), 0.2);
  await film.run(0.5);
  await film.still('search');
  await film.press(hit, 0.6);
  const again = button(app, t('reprint.title'));
  await film.turn(() => expect(again).toBeVisible());

  // Its versions.
  film.say(words.version);
  await film.look(undefined, 1, 1);
  await film.run(1.1);
  await film.still('project');
  const object = app.locator('canvas');
  await film.look(object, 1.12, 1.3);
  await film.drag(object, [-170, 10], 1.5);
  await film.still('turned');
  film.say(words.change);
  await film.press(app.getByRole('radio').nth(1).locator('..'), 0.7);
  await film.turn(() => expect(app.getByText(t('files.removed'), { exact: true }).first()).toBeVisible());
  await film.run(1.9);
  await film.still('compared');

  // All it takes.
  await film.look(again, 1, 1);
  await film.press(again, 1);
  await film.still('again');
  const dialog = app.getByRole('dialog');
  await film.turn(() => expect(dialog.getByText(t('reprint.enough'))).toBeVisible());
  film.say(words.spool);
  await film.look(dialog, 1, 0.6);
  await film.run(0.8);
  await film.still('window');
  await film.look(dialog.getByRole('listitem').first(), 1.75, 1.1);
  await film.run(2.6);
  await film.still('spool');
  film.say(words.settings);
  await film.look(dialog.locator('dl').first(), 1.75, 1);
  await film.run(2.9);
  await film.still('settings');
  film.say(words.print);
  await film.look(dialog, 1, 1);
  await film.run(0.3);
  await film.press(dialog.getByRole('link', { name: t('common.download') }).or(button(dialog, t('common.download'))), 0.9);
  await film.run(0.4);
  await film.still('print');

  // And there it is.
  const rise = (share: number): Partial<Scene> => ({ turn: between(-34, 8, slow(share)), aside: between(0, ASIDE, slow(share)), near: between(1.18, 1.05, share) });
  film.play(9, rise);
  film.play(4, (share) => ({ level: share < 1 ? 65 * share : 100 }));
  film.show(false);
  await film.run(3);
  await film.still('rising');
  await film.run(0.8);
  film.shout(words.again);
  await film.run(1.9);
  film.shout('');
  await film.run(0.3);
  film.close();
  await film.run(3.4);
  await film.still('end');
  console.log(`  ${language}: ${film.seconds.toFixed(1)} s`);
  await film.end();
}

test('the film', async ({ browser }) => {
  const api = new Api();
  const bare = await browser.newContext({ viewport: APP, locale: 'en-US' });
  await settle(api, bare, HERE);
  const known = await api.call<Project[]>('GET', '/projects');
  const projects = known.length ? await named(api, known) : await fill(api, await bare.newPage(), HERE);
  await bare.close();
  pretend();
  await api.call('PUT', '/integrations/cost', { enabled: true, settings: { currency: 'EUR', filament_price: 24, power: 110, electricity_price: 0.25 } });
  await expect
    .poll(async () => {
      const settings = { address: 'http://127.0.0.1:7912' };
      return (await api.call<{ state: { problem: string | null } }>('PUT', '/integrations/spoolman', { enabled: true, settings })).state.problem;
    })
    .toBeNull();

  for (const language of (process.env.ONLY ? [process.env.ONLY] : ['en', 'fr']) as ('en' | 'fr')[]) {
    await dress(api, projects, language);
    const context = await browser.newContext({
      viewport: APP, deviceScaleFactor: DENSITY, locale: WORDS[language].locale, colorScheme: 'light', acceptDownloads: true,
    });
    await settle(api, context, HERE);
    const app = await context.newPage();
    await app.clock.install({ time: NOW });
    await app.goto(HERE);
    await app.clock.pauseAt(new Date(NOW.getTime() + 60_000));
    await shoot(browser, app, language);
    await context.close();
  }
});
