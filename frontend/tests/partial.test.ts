import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import { defineComponent, h } from 'vue';

import type { Cost, Piece, Plate, Print, Project } from '@/api/client';
import PrintList from '@/components/PrintList.vue';
import { router } from '@/router';
import { lostOf, numbered } from '@/views/project/pieces';
import PrintDialog from '@/views/project/PrintDialog.vue';
import WhatFailed from '@/views/project/WhatFailed.vue';

import { EMPTY, NOBODY, open, serve, TAKEN } from './server';

vi.mock('@/three/read', () => ({ formatOf: () => undefined }));

const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');

const square = (x: number, y: number, side = 20) => [[x, y], [x + side, y], [x + side, y + side], [x, y + side]];
const piece = (name: string, grams: number | null, at: [number, number] = [0, 0], label = name.toUpperCase()): Piece =>
  ({ label, name, grams, outline: square(...at) });
const PIECES = [piece('chest', 67, [160, 160]), piece('legs', 68, [40, 160]), piece('hips', 41, [160, 40]), piece('arms', 26, [40, 40])];
const plate = (pieces: Piece[], more: Partial<Plate> = {}): Plate => ({
  number: 1, name: '', seconds: 31500, grams: 202, layers: null, filaments: [], objects: [], picture: false, pieces, ...more,
});
const COST: Cost = {
  total: 7.7, currency: 'EUR', parts: { filament: 7, failures: 0.63 }, basis: {}, sale: null, filaments: [],
};
const projectOf = (plates: Plate[], prints: Print[] = [], cost: Cost | null = COST): Project => ({
  id: 'p1', title: 'Figure', description: '', status: 'active', role: 'owner', tags: [], cover: null, folder: 'figure', ...NOBODY, size: TAKEN,
  created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z', notes: [], links: [], hardware: [], complete: EMPTY,
  made: null, planned: [], prints, photos: [], members: [],
  files: [{
    id: 'f1', name: 'figure.gcode', role: 'sliced', color: null, cleaned: true, good: null, quantity: 1, yields: 1,
    versions: [{
      number: 1, size: 10, sha256: 'x', comment: '', sent_as: null, created_at: '2026-12-21T18:00:00Z', author: null,
      analysis: 'done', shape: null, picture: null, light: [], cost, side: 0, sources: [],
      details: {
        slicer: null, printer: 'U1', nozzle: null, layer_height: null, plates, bed: square(0, 0, 220), personal: [], variants: [], photos: 0,
      },
    }],
  }],
});
const PRINT: Print = {
  id: 'pr1', printed_at: '2026-12-23T17:30:00Z', result: 'partial', cause: 'adhesion', version: { file_id: 'f1', number: 1 },
  file_name: 'figure.gcode', number: 1, plate: null, printer: 'U1', seconds: 30100, grams: 184.7, notes: '', author: null,
  photos: [], spools: [], cost: null, failed_pieces: [{ label: 'HIPS', name: 'hips' }], lost: 23.7, lost_cost: null,
};

describe('the objects of a plate', () => {
  it('are numbered as people read, those of the same name together', () => {
    const copies = [[100, 10], [10, 100], [100, 102], [10, 12]].map(([x = 0, y = 0], at) => piece('foot', 1, [x, y], `FOOT_${at}`));
    const found = numbered([copies[0], piece('body', 9, [50, 50]), ...copies.slice(1)].flatMap((one) => one ?? []));
    expect(found.map(({ label, number }) => [number, label])).toEqual([
      [1, 'FOOT_1'], [2, 'FOOT_2'], [3, 'FOOT_3'], [4, 'FOOT_0'], [5, 'BODY'],
    ]);
  });

  it('keep the order of the slicer when nothing says where they are', () => {
    const bare = PIECES.map((one) => ({ ...one, outline: [] }));
    expect(numbered(bare).map(({ name }) => name)).toEqual(['chest', 'legs', 'hips', 'arms']);
    expect(numbered([])).toEqual([]);
  });

  it.each([
    ['what the printer did not lay down is not lost', ['HIPS'], 184.7, 23.7],
    ['a whole object, when nothing was spared', ['HIPS'], 202, 41],
    ['a purge that the file did not announce', ['HIPS'], 210, 41],
    ['two of them', ['HIPS', 'ARMS'], 190, 55],
    ['one that never started', ['ARMS'], 170, 0],
    ['all of them', ['CHEST', 'LEGS', 'HIPS', 'ARMS'], 150, 150],
  ])('weigh what was lost: %s', (_, failed, used, lost) => {
    expect(lostOf(plate(PIECES), failed, used)).toBe(lost);
  });

  it('say nothing without a name, a weight or a plate', () => {
    expect(lostOf(plate(PIECES), [], 100)).toBeUndefined();
    expect(lostOf(plate(PIECES), ['UNKNOWN'], 100)).toBeUndefined();
    expect(lostOf(plate([piece('a', null), piece('b', 2)]), ['A'], 100)).toBeUndefined();
    expect(lostOf(undefined, ['A'], 100)).toBeUndefined();
  });
});

describe('saying what failed', () => {
  const show = (pieces: Piece[], more = {}) =>
    mount(WhatFailed, { props: { plate: plate(pieces), bed: square(0, 0, 220), used: 184.7, stopped: [], failed: [], typed: '', ...more } });

  it('shows the plate from above, with the numbers of the list', async () => {
    const wrapper = show(PIECES);
    expect(wrapper.findAll('li').map((one) => one.text())).toEqual(['1chest67 g', '2legs68 g', '3hips41 g', '4arms26 g']);
    expect(wrapper.findAll('.piece text').map((one) => one.text())).toEqual(['1', '2', '3', '4']);
    // Its back is at the top.
    expect(wrapper.findAll('.piece polygon')[0]?.attributes('points')).toBe('160,60 180,60 180,40 160,40');
    // The list has a box for each: the plan is a second way for a finger.
    expect(wrapper.get('svg').attributes('aria-hidden')).toBe('true');
    expect(wrapper.text()).toContain('Lost: 185 g out of 185 g');
    expect(wrapper.text()).toContain('Nothing is ticked: the whole print counts as lost.');
    await wrapper.findAll('.piece')[2]?.trigger('click');
    expect(wrapper.emitted('update:failed')?.at(-1)).toEqual([['HIPS']]);
    await wrapper.setProps({ failed: ['HIPS'], lost: 23.7, rate: { price: 0.035, currency: 'EUR' } });
    expect(wrapper.findAll('.piece.failed text').map((one) => one.text())).toEqual(['3']);
    expect(wrapper.get('.sum').text()).toBe('Lost: 24 g out of 185 gabout €0.83');
    expect(wrapper.text()).not.toContain('Nothing is ticked');
    await wrapper.get('li:nth-child(3) button').trigger('click');
    expect(wrapper.emitted('update:failed')?.at(-1)).toEqual([[]]);
  });

  it('says what the printer stopped, and when it knows it', async () => {
    const wrapper = show(PIECES, { stopped: ['HIPS', 'ARMS'], failed: ['HIPS'], lost: 23.7 });
    expect(wrapper.findAll('li').map((one) => one.find('.check .muted').exists() && one.get('.check .muted').text())).toEqual([
      false, false, 'Stopped by the printer at 24 g.', 'Stopped by the printer.',
    ]);
    // With another one, nobody knows which of them took what.
    await wrapper.setProps({ failed: ['HIPS', 'CHEST'], lost: 90 });
    expect(wrapper.get('li:nth-child(3) .muted').text()).toBe('Stopped by the printer.');
  });

  const copies = (names: (at: number) => string) =>
    Array.from({ length: 12 }, (_, at) => piece(names(at), 13, [10 + (at % 4) * 50, 150 - Math.floor(at / 4) * 50], `L${at}`));

  it('lets people touch the plan when there are many', async () => {
    const wrapper = show(copies(() => 'foot'), { stopped: ['L2', 'L7'], failed: ['L2', 'L7'], lost: 19 });
    expect(wrapper.find('ul').exists()).toBe(false);
    expect(wrapper.get('.said').text()).toBe('foot, 12 timesFailed: 3 and 8Stopped by the printer. Touch an object on the plate to add it or to take it away.');
    const boxes = wrapper.findAll('[role="checkbox"]');
    expect(boxes.map((one) => one.attributes('aria-checked'))).toEqual(Array.from({ length: 12 }, (_, at) => String([2, 7].includes(at))));
    expect(boxes[2]?.attributes('aria-label')).toBe('3, foot');
    await boxes[2]?.trigger('keydown', { key: ' ' });
    expect(wrapper.emitted('update:failed')?.at(-1)).toEqual([['L7']]);
    await wrapper.setProps({ failed: ['L7', 'L0'] });
    expect(wrapper.get('.said').text()).not.toContain('Stopped');
  });

  it('names those that are not alike', () => {
    expect(show(copies((at) => `moon ${at}`), { failed: ['L3'] }).get('.said').text()).toContain('12 objectsFailed: 4 (moon 3)');
    const unnamed = show(copies(() => ''), { failed: ['L3'] });
    expect(unnamed.get('.said').text()).toContain('12 objectsFailed: 4');
    expect(unnamed.get('[role="checkbox"]').attributes('aria-label')).toBe('1, Object 1');
  });

  it('draws nothing of a file that does not say where they are, and asks for a weight that it does not know', () => {
    const bare = PIECES.map((one) => ({ ...one, outline: [], grams: null }));
    const wrapper = show(bare, { bed: [] });
    expect(wrapper.find('svg').exists()).toBe(false);
    expect(wrapper.findAll('li').map((one) => one.text())).toEqual(['chest', 'legs', 'hips', 'arms']);
    expect(wrapper.text()).toContain('Lost filament (g)');
    expect(wrapper.text()).toContain('While it is empty, the whole print counts as lost.');
  });

  it('finds its frame without a bed', () => {
    const wrapper = show(PIECES, { bed: [] });
    expect(wrapper.find('.bed').exists()).toBe(false);
    expect(wrapper.get('svg').attributes('viewBox')).toBe('-3.5 -3.5 147 147');
  });

  it('says no number of a print without a weight', () => {
    expect(show(PIECES, { used: 0 }).find('.sum').exists()).toBe(false);
  });
});

describe('writing a partial print down', () => {
  const start = async (project: Project, more = {}) => {
    const requests = serve({
      'GET /prints': [], 'POST /projects/p1/prints': { id: 'new' }, 'PUT /projects/p1/prints/pr1': { id: 'pr1' },
    });
    const [file] = project.files;
    const [version] = file?.versions ?? [];
    const chosen = file && version ? { file, version } : undefined;
    await open(defineComponent({ render: () => h(PrintDialog, { open: true, project, chosen, ...more }) }));
    return () => requests.filter(({ route }) => route.includes('/projects/p1/prints')).at(-1)?.body;
  };
  const save = async () => {
    await dialog().get('form').trigger('submit');
    await flushPromises();
  };
  const result = (value: string) => dialog().get(`input[value="${value}"]`).setValue();
  const box = (name: string) => dialog().findAll('li').find((one) => one.text().includes(name))?.get('button');

  it('takes the objects, and works the weight out', async () => {
    const sent = await start(projectOf([plate(PIECES)]));
    expect(dialog().text()).not.toContain('What failed?');
    await result('partial');
    await box('hips')?.trigger('click');
    // Without the part of the cost that prints pay for those that fail.
    expect(dialog().get('.sum').text()).toBe('Lost: 41 g out of 202 gabout €1.44');
    await save();
    expect(sent()).toMatchObject({ result: 'partial', failed_pieces: ['HIPS'], lost: 41, grams: 202 });
  });

  it('says nothing of them once it is not partial any more', async () => {
    const sent = await start(projectOf([plate(PIECES)]));
    await result('partial');
    await box('hips')?.trigger('click');
    await result('failed');
    await save();
    expect(sent()).toMatchObject({ result: 'failed', failed_pieces: [], lost: null });
  });

  it('starts with what the printer stopped, of the objects that the plate has', async () => {
    const offer = {
      id: 'o1', project_id: 'p1', project: 'Figure', version: PRINT.version, file_name: 'figure.gcode', number: 1, plate: null, sure: true,
      printer: 'U1', printed_at: '2026-12-23T17:30:00Z', result: 'partial', seconds: 30100, grams: 184.7, object: null, plates: 1, pieces: 4,
      filament: [{ material: 'PLA', color: null, grams: 184.7, loaded: false }], stopped: ['HIPS', 'SOMETHING ELSE'],
    };
    const sent = await start(projectOf([plate(PIECES)]), { offer });
    expect(dialog().text()).toContain('Stopped by the printer at 24 g.');
    await save();
    expect(sent()).toMatchObject({ offer: 'o1', result: 'partial', failed_pieces: ['HIPS'], lost: 23.7, grams: 184.7 });
  });

  it('forgets those of another plate', async () => {
    const sent = await start(projectOf([plate(PIECES), plate([piece('lid', 5), piece('box', 9, [50, 50])], { number: 2, grams: 14 })]));
    await result('partial');
    await box('hips')?.trigger('click');
    const plates = dialog().findAll('label').find((one) => one.text() === 'Plate')?.attributes('for');
    await dialog().get(`#${plates}`).setValue('2');
    expect(dialog().findAll('li').map((one) => one.text())).toEqual(['1lid5 g', '2box9 g']);
    await save();
    expect(sent()).toMatchObject({ plate: 2, failed_pieces: [], lost: null });
  });

  it('asks for a weight when the file does not tell its objects apart', async () => {
    const sent = await start(projectOf([plate([])], [], null));
    await result('partial');
    const field = () => {
      const found = dialog().findAll('label').find((one) => one.text() === 'Lost filament (g)');
      return dialog().get<HTMLInputElement>(`#${found?.attributes('for')}`);
    };
    expect(dialog().get('.sum').text()).toBe('Lost: 202 g out of 202 g');
    await field().setValue('300');
    expect(dialog().get('.sum').text()).toBe('Lost: 202 g out of 202 g');
    await field().setValue('30');
    await save();
    expect(sent()).toMatchObject({ failed_pieces: [], lost: 30 });
  });

  it('is corrected with what was ticked, at the cost that it had', async () => {
    const print = { ...PRINT, cost: { ...COST, total: 6.2 }, lost_cost: 0.8 };
    const sent = await start(projectOf([plate(PIECES)], [print]), { print });
    expect(dialog().get('.sum').text()).toBe('Lost: 24 g out of 185 gabout €0.80');
    await box('hips')?.trigger('click');
    // What was worked out of it goes with it.
    expect(dialog().text()).toContain('Nothing is ticked');
    await box('arms')?.trigger('click');
    await save();
    expect(sent()).toMatchObject({ failed_pieces: ['ARMS'], lost: 8.7 });
  });

  it('keeps what failed of a file that is gone', async () => {
    const print = { ...PRINT, version: null };
    const sent = await start({ ...projectOf([], [print]), files: [] }, { print });
    expect(dialog().text()).toContain('Lost: 24 g out of 185 g');
    await save();
    expect(sent()).toMatchObject({ failed_pieces: ['HIPS'], lost: 23.7 });
  });
});

describe('the line of a partial print', () => {
  const told = (more: Partial<Print>) =>
    mount(PrintList, { props: { prints: [{ project_id: 'p1', print: { ...PRINT, ...more } }], empty: '' }, global: { plugins: [router] } }).text();
  const failed = (...names: string[]) => names.map((name, at) => ({ label: `L${at}`, name }));

  it('names what failed, then why, and how much of it is lost', () => {
    const text = told({});
    expect(text).toContain('Failed: hips. Came off the plate');
    expect(text).toContain('185 g, 24 g of it lost');
  });

  it('counts those of the same name, and those without one', () => {
    expect(told({ failed_pieces: failed('foot', 'hips', 'foot'), cause: null })).toContain('Failed: foot, 2 times and hips');
    expect(told({ failed_pieces: failed('', '') })).toContain('Failed: 2 objects. Came off the plate');
    expect(told({ failed_pieces: [], lost: null })).not.toContain('lost');
  });
});
