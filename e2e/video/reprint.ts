import { type Browser, expect, type Page } from '@playwright/test';

import { HERE } from '../screenshots/instance';
import { APP, between, Film, type Scene } from './film';
import { button, saysIn, WORDS } from './words';

/** The part was printed in November 2026. */
export const NOW = new Date('2027-06-14T09:30:00Z');
/** How long the application is there, in seconds. */
const LENGTH = 20.9;

const slow = (x: number) => x * x * (3 - 2 * x);

/** A part breaks, and is printed again. */
export async function shoot(browser: Browser, app: Page, language: 'en' | 'fr'): Promise<void> {
  const words = WORDS[language];
  const t = saysIn(language);
  const film = await Film.open(browser, app, { name: `reprint-${language}`, length: LENGTH, end: words.end });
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
  await film.look(object, 1.06, 1.3);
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
