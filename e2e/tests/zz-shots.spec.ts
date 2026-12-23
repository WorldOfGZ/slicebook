import { test } from './fixtures';
import { OWNER_STATE } from './fixtures';

const OUT = process.env.SHOTS as string;
test.use({ storageState: OWNER_STATE, locale: 'fr-FR' });
test('shots', async ({ page }) => {
  test.setTimeout(120_000);
  const projects = await (await page.request.get('/api/v1/projects')).json();
  const id = projects[0].id as string;
  const project = await (await page.request.get(`/api/v1/projects/${id}`)).json();
  const version = { file_id: project.files[0].id, number: 1 };
  const printer = { id: '11111111-1111-7111-8111-111111111111', name: 'Snapmaker U1', activity: 'printing', progress: 0.12, left: 9960, job: null, unknown: true, file: 'red mug_PLA_3h1m.gcode' };
  const list = projects.length ? [{ ...projects[0], id, title: 'Tasse rouge' }, { ...projects[0], id: '22222222-1111-7111-8111-111111111111', title: 'Boite à vis' }] : [];
  const job = (day: number, more = {}) => ({ printer: 'Snapmaker U1', printed_at: `2026-12-${day}T16:42:00Z`, result: 'success', seconds: 10860, grams: 82.4, filament: [{ material: 'PLA', color: '#c02020', grams: 82.4 }], file: 'red mug_PLA_3h1m.gcode', version: null, plate: null, offer: null, ...more });
  const jobs = [job(23), job(22, { file: 'cube_PLA_18m.gcode', seconds: 1080, grams: 6.2 }), job(21, { result: 'failed', file: 'Four_in_Orbit_plate_2_PLA_5h12m.gcode', seconds: 4200, grams: 21 }), job(20, { file: 'crochet.gcode', seconds: 2400, grams: 11 }), job(19), job(18)];
  await page.route('**/api/v1/printers', (route) => route.fulfill({ json: [printer] }));
  await page.route('**/api/v1/projects', (route) => route.fulfill({ json: list }));
  await page.route('**/fits', (route) => route.fulfill({ json: [{ project_id: id, version, plate: null }, { project_id: '22222222-1111-7111-8111-111111111111', version, plate: null }] }));
  await page.route('**/printer-jobs', (route) => route.fulfill({ json: { jobs, away: ['Voron'] } }));
  await page.route('**/api/v1/session', async (route) => {
    const answer = await route.fetch();
    const json = await answer.json();
    await route.fulfill({ response: answer, json: { ...json, journal: 'used', features: ['printer_source'] } });
  });
  for (const scheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 860 });
      const shot = (name: string) => page.screenshot({ path: `${OUT}/${name}-${scheme}-${width}.png` });
      await page.goto('/');
      await page.getByText('imprime autre chose').waitFor();
      await shot('home');
      await page.getByRole('button', { name: /Choisir son projet/ }).click();
      await page.getByRole('dialog').getByLabel('Fichier').waitFor();
      await shot('claim');
      await page.goto(`/projects/${id}`);
      await page.getByRole('button', { name: 'Noter une impression' }).first().click();
      await shot('print');
      await page.getByRole('button', { name: "Remplir depuis l'imprimante" }).click();
      await page.getByText('cube_PLA').waitFor();
      await shot('list');
      await page.getByText('cube_PLA').click();
      await page.getByText('Rempli avec').waitFor();
      await shot('filled');
    }
  }
});
