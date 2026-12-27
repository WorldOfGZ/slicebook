import { type Browser, expect, type Page } from '@playwright/test';

import { type Api, HERE, inside, type Project } from '../screenshots/instance';
import { between, Film, out, type Scene, smooth } from './film';
import { button, saysIn, WORDS } from './words';

export const NOW = new Date('2026-12-22T14:30:00Z');
const LATER = new Date('2027-06-14T09:30:00Z');
/** How long the application is there, in seconds. */
const LENGTH = 25.3;

/** What is bought, by reference: its category, its shape, the price of a pack, how many it holds, and how many it takes. */
const ARTICLES: [string, { en: string; fr: string }, string, number, number, number][] = [
  ['IF-M3-57', { en: 'Threaded inserts', fr: 'Inserts' }, 'insert', 9, 100, 3],
  ['DIN 912', { en: 'Screws', fr: 'Visserie' }, 'screw', 6, 100, 3],
];
/** How far the pretend printer is. */
const PRINTED = 0.62;

/** What it takes to make the camera mount, on a sheet where nothing is ticked, and a printer at work. */
export async function prepare(api: Api, { id, files }: Project, language: 'en' | 'fr'): Promise<void> {
  const words = WORDS[language];
  const { articles } = await api.call<{ articles: { id: string; reference: string }[] }>('GET', '/articles');
  for (const [reference, category, shape, price, pack, quantity] of ARTICLES) {
    const about = { name: words.articles[reference], category: category[language], shape, reference, price, pack };
    const known = articles.find((one) => one.reference === reference);
    if (known) await api.call('PUT', `/articles/${known.id}`, about);
    else {
      const { id: article_id } = await api.call<{ id: string }>('POST', '/articles', about);
      await api.call('POST', `/projects/${id}/articles`, [{ article_id, quantity }]);
    }
  }
  // Its parts are printed one by one: the assembly is only there to be looked at.
  await api.call('PATCH', `/projects/${id}/files/${files.find(({ name }) => name === 'assembly.3mf')?.id}`, { quantity: 0 });
  await api.call('DELETE', `/projects/${id}/sheet/ticks`);

  // One that does not answer yet would only be asked again much later.
  const answers = 'import socket; print(socket.socket().connect_ex(("127.0.0.1", 7125)))';
  await expect.poll(() => inside('python', '-c', answers)).toBe('0');
  const printer = { name: words.printer, settings: { address: 'http://127.0.0.1:7125' } };
  const [known] = await api.call<{ id: string }[]>('GET', '/printers');
  if (known) await api.call('PUT', `/printers/${known.id}`, printer);
  else await api.call('POST', '/printers', { kind: 'moonraker', ...printer });
  await expect.poll(async () => (await api.call<{ activity: string }[]>('GET', '/printers'))[0]?.activity, { timeout: 30_000 }).toBe('printing');
  const { settings } = await api.call<{ settings: object }>('GET', '/settings');
  await api.call('PUT', '/settings', { ...settings, public_address: 'https://prints.example.com' });
}

/** Everything around the arm, seen from a little further. `share` is 0 for the arm alone. */
const around = (share: number): Partial<Scene> => ({
  near: between(0.92, 0.8, share), tall: between(0.82, 0.62, share), middle: [between(-4, 0, share), between(-6, 0, share), between(24, 51, share)],
});

/** A whole project: what it takes, what is done, the object, and the day when it is made again. */
export async function shoot(browser: Browser, app: Page, language: 'en' | 'fr', { id, files }: Project): Promise<void> {
  const words = WORDS[language].project;
  const { title } = WORDS[language].projects['Camera mount'] ?? { title: '' };
  const t = saysIn(language);
  const film = await Film.open(browser, app, { name: `project-${language}`, length: LENGTH, end: WORDS[language].end });
  const fileOf = (name: string) => files.find((one) => one.name === name)?.id;
  /** Let the application answer, where one sees it. */
  const pause = (seconds: number) => film.run(seconds, async () => undefined);

  // A file, then all that comes with it.
  film.play(8.6, (share) => ({ turn: between(-22, 4, share), aside: 0.24 }));
  film.play(0.1, () => around(0));
  film.shout(words.file);
  await film.run(2.5);
  await film.still('file');
  film.shout('');
  await film.run(0.3);
  film.shout(words.rest);
  film.play(1.4, (share) => around(smooth(share)));
  film.play(2.4, (share) => ({ apart: between(9, 1, out(share)) }));
  await film.run(4);
  await film.still('rest');

  // All the projects, then this one.
  await app.goto(`${HERE}/projects`);
  const card = app.getByRole('link', { name: title }).first();
  await film.turn(() => expect(card).toBeVisible());
  film.say(words.all);
  film.show(true);
  await film.run(1);
  film.clear();
  await film.look([640, 586], 1, 1.7);
  await film.run(1.6);
  await film.still('all');
  await film.look(card, 1.2, 1.1);
  await film.press(card, 1);

  // What changed between two versions.
  const compared = app.getByRole('radio').nth(1).locator('..');
  await film.turn(async () => {
    await expect(compared).toBeVisible();
    await expect(app.locator('[aria-busy="true"]')).toHaveCount(0);
  });
  film.say(words.versions);
  await film.look(app.locator('canvas'), 1, 1.1);
  await film.press(compared, 0.9);
  await film.turn(() => expect(app.getByText(t('files.removed'), { exact: true }).first()).toBeVisible());
  await film.run(2);
  await film.still('versions');

  // All it takes.
  const parts = app.getByRole('region', { name: t('complete.title') });
  film.say(words.needs);
  await film.look(undefined, 1, 0.9);
  await film.scroll(parts, 1.1);
  await film.look(parts, 1.3, 0.9);
  await film.run(2.4);
  await film.still('needs');
  const sheet = parts.getByRole('link', { name: t('sheet.title') }).or(button(parts, t('sheet.title')));
  await film.press(sheet, 0.8);

  // What is ready, and what is not.
  const box = (key: string, said: Record<string, string>) =>
    app.getByRole('checkbox', { name: Object.entries(said).reduce((all, [name, value]) => all.replace(`{${name}}`, value), t(key)) });
  const [insert, screw] = ARTICLES.map(([reference, , , , , quantity]) =>
    box('sheet.line', { count: t('complete.times').replace('{n}', String(quantity)), name: WORDS[language].articles[reference] ?? '' }));
  const joint = box('sheet.box', { n: '1', name: 'ball-joint.gcode' });
  await film.turn(() => expect(joint).toBeVisible());
  film.say(words.done);
  await film.look(undefined, 1, 0.8);
  await film.run(0.4);
  for (const [at, one] of [insert, screw, joint].entries()) {
    if (one) await film.press(one, at === 1 ? 0.45 : 0.75);
    await pause(0.35);
  }
  await film.go([700, 560], 0.6);
  await film.run(0.5);
  await film.still('done');

  // The last part, on the printer.
  film.say(words.printing);
  await film.press(app.getByRole('navigation').getByRole('link', { name: t('nav.home'), exact: true }).first(), 0.8);
  const row = app.getByRole('progressbar').first();
  await film.turn(() => expect(row).toBeVisible());
  await film.look(row, 1, 1.2);
  await film.run(1.8);
  await film.still('printing');

  // It grows, then everything finds its place.
  film.play(9, (share) => ({ turn: between(-30, 6, smooth(share)), aside: between(0.19, 0.24, smooth(Math.min(1, share * 2))) }));
  film.play(0.1, () => ({ ...around(0), apart: -1 }));
  film.play(3, (share) => ({ level: share < 1 ? between(64 * PRINTED, 65, share) : 100 }));
  film.show(false);
  await film.run(0.6);
  film.shout(words.layers);
  await film.run(1.4);
  await film.still('rising');
  await film.run(1);
  film.shout('');
  film.play(1.2, (share) => around(smooth(share)));
  film.play(1.5, (share) => ({ apart: between(9, 1, out(share)) }));
  await film.run(1.6);
  film.play(2, (share) => ({ apart: 1 - smooth(share) }));
  await film.run(0.7);
  film.play(1.6, (share) => around(1 - smooth(share)));
  await film.run(0.6);
  film.shout(words.there);
  await film.run(2.4);
  await film.still('there');

  // Months later, the code on the box leads to all it takes.
  await app.clock.pauseAt(LATER);
  await app.goto(`${HERE}/projects/${id}?file=${fileOf('arm.gcode')}`);
  const dialog = app.getByRole('dialog');
  await film.turn(async () => {
    await button(app, t('project.menu')).click();
    await app.getByRole('menuitem', { name: t('label.open') }).click();
    await expect(dialog).toBeVisible();
  }, 0.01);
  await film.look(dialog.locator('.preview'), 1.5, 0.01);
  film.say(words.label);
  film.show(true);
  await film.run(1);
  film.clear();
  await film.run(1.5);
  await film.still('label');
  await app.goto(`${HERE}/projects/${id}?file=${fileOf('arm.gcode')}&print=1`);
  await film.turn(async () => {
    await expect(dialog.getByText(t('reprint.enough'))).toBeVisible();
    // Nobody came here with the keyboard.
    await app.evaluate(() => (document.activeElement as HTMLElement).blur());
  }, 0.5);
  film.say(words.later);
  await film.look(dialog, 1.05, 1.1);
  await film.run(3.2);
  await film.still('later');

  film.play(5, (share) => ({ ...around(0), turn: between(-14, 6, out(share)), aside: 0.23, apart: 0 }));
  film.show(false);
  await film.run(0.5);
  film.close();
  await film.run(3.9);
  await film.still('end');
  console.log(`  project, ${language}: ${film.seconds.toFixed(1)} s`);
  await film.end();
}
