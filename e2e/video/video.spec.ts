import { expect, test } from '@playwright/test';

import { Api, docker, CONTAINER, fill, HERE, pretend, type Project, settle, sql } from '../screenshots/instance';
import { APP, DENSITY } from './film';
import * as whole from './project';
import * as reprint from './reprint';
import { WORDS } from './words';

const FILMS = { project: whole, reprint };
const ORDER = Object.keys(WORDS.en.projects);

/** The examples, as someone who speaks this language would have written them. */
async function dress(api: Api, projects: Map<string, Project>, language: 'en' | 'fr', now: Date): Promise<void> {
  const words = WORDS[language];
  const other = WORDS[language === 'en' ? 'fr' : 'en'];
  for (const [name, { title, tags, description }] of Object.entries(words.projects)) {
    await api.call('PATCH', `/projects/${projects.get(name)?.id}`, { title, tags, ...(description && { description }) });
  }
  const camera = projects.get('Camera mount');
  const arm = camera?.files.find((one) => one.name === 'arm.stl');
  for (const [at, comment] of words.comments.entries()) {
    await api.call('PATCH', `/projects/${camera?.id}/files/${arm?.id}/versions/${at + 1}`, { comment });
  }
  await api.call('PUT', `/projects/${camera?.id}/files/${arm?.id}/good`, { number: 3 });
  const sliced = camera?.files.find((one) => one.name === 'arm.gcode');
  await api.call('PATCH', `/projects/${camera?.id}/files/${sliced?.id}/versions/1`, { comment: words.sliced });
  const { notes } = await api.call<{ notes: { id: string; title: string; revision: number }[] }>('GET', `/projects/${camera?.id}`);
  for (const [at, note] of words.notes.entries()) {
    const known = notes.find(({ title }) => title === note.title || title === other.notes[at]?.title);
    await api.call('PUT', `/projects/${camera?.id}/notes/${known?.id}`, { ...note, revision: known?.revision });
  }
  const quote = (text: string) => `'${text.replaceAll("'", "''")}'`;
  sql(
    `UPDATE prints SET notes = ${quote(words.note)} WHERE result = 'success' AND file_name = 'arm.gcode'`,
    `UPDATE prints SET notes = ${quote(words.lifted)} WHERE result = 'partial' AND file_name = 'arm.stl'`,
    `UPDATE prints SET printer = ${quote(words.printer)}, spools = replace(spools, ${quote(other.used)}, ${quote(words.used)})`,
    `UPDATE file_versions SET details = replace(details, ${quote(other.printer)}, ${quote(words.printer)})`,
    ...ORDER.map((name, at) => `UPDATE projects SET updated_at = '${new Date(now.getTime() - (at + 1) * 86_400_000).toISOString().slice(0, 10)} 10:00:00' WHERE id = ${quote(projects.get(name)?.id.replaceAll('-', '') ?? '')}`),
  );
  docker('exec', '-u', '1000:1000', CONTAINER, 'python', '-c', 'import sys; open("/tmp/words.json", "w").write(sys.argv[1])', JSON.stringify(words.spools));
}

/** The examples that a film of before left there, in the language of that film. */
async function named(api: Api, known: Project[]): Promise<Map<string, Project>> {
  const names = Object.values(WORDS).flatMap(({ projects }) => Object.entries(projects));
  const whole = await Promise.all(known.map(({ id }) => api.call<Project>('GET', `/projects/${id}`)));
  return new Map(whole.map((one) => [names.find(([, { title }]) => title === one.title)?.[0] ?? '', one]));
}

test('the films', async ({ browser }) => {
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

  // ONLY=fr and FILM=reprint take one of them alone.
  const languages = (process.env.ONLY ? [process.env.ONLY] : ['en', 'fr']) as ('en' | 'fr')[];
  const films = (process.env.FILM ? [process.env.FILM] : ['project', 'reprint']) as (keyof typeof FILMS)[];
  const camera = projects.get('Camera mount');
  if (!camera) throw new Error('no camera mount');
  for (const language of languages) {
    for (const name of films) {
      const { NOW } = FILMS[name];
      await dress(api, projects, language, NOW);
      if (name === 'project') await whole.prepare(api, camera, language);
      const context = await browser.newContext({
        viewport: APP, deviceScaleFactor: DENSITY, locale: WORDS[language].locale, colorScheme: 'light', acceptDownloads: true,
      });
      await settle(api, context, HERE);
      const app = await context.newPage();
      await app.clock.install({ time: NOW });
      await app.goto(HERE);
      await app.clock.pauseAt(new Date(NOW.getTime() + 60_000));
      await FILMS[name].shoot(browser, app, language, camera);
      await context.close();
    }
  }
});
