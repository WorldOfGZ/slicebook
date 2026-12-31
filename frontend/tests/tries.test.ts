import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';

import type { Details, Plate, Print, Project, ProjectFile, Slicing, Version } from '@/api/client';
import PrintedCard from '@/views/project/PrintedCard.vue';
import { swapsBetween, threadsOf } from '@/views/project/tries';

import { serve } from './server';

const SLICING: Slicing = {
  partial: false, scarf: false, supports_manual: false, supports_on_plate: false, extras: [], changed: [], others: {}, objects: [],
  walls: 2, infill: 15, pattern: 'grid', brim: 'none', brim_width: 0, filaments: [{ type: 'PETG', nozzle: 245, bed: 60 }],
};
const details = (slicing: Partial<Slicing> | null, plates = 1): Details => ({
  slicer: 'OrcaSlicer 2.5.4', printer: 'Voron 2.4', nozzle: 0.4, layer_height: 0.2, bed: [], personal: [], variants: [], photos: 0,
  plates: Array.from({ length: plates }, (_, at) => ({ number: at + 1, name: '', objects: [], picture: false, filaments: [], pieces: [] }) as Plate),
  slicing: slicing && { ...SLICING, ...slicing },
});
const version = (number: number, its: Details | null = details({}), sources: Version['sources'] = []) =>
  ({ number, details: its, sources, picture: null }) as unknown as Version;
const file = (id: string, ...versions: Version[]) => ({ id, name: `${id}.gcode`, versions }) as unknown as ProjectFile;
const print = (id: string, result: Print['result'], number: number | null, more: Partial<Print> = {}): Print => ({
  id, result, number, printed_at: '2026-12-20T17:30:00Z', cause: null, version: number ? { file_id: 'arm', number } : null, file_name: 'arm.gcode', plate: null,
  printer: '', seconds: null, grams: null, notes: '', author: 'owner', photos: [], spools: [], cost: null, failed_pieces: [], lost: null, lost_cost: null, ...more,
});
const project = (files: ProjectFile[], ...prints: Print[]) => ({ id: 'p1', files, prints }) as unknown as Project;
const spool = (name: string) => ({ id: name, name }) as unknown as Print['spools'][number];

const ARM = file('arm', version(1), version(2), version(3));
const LID = file('lid', version(1));
/** The tries before each plate went well, for the version of the last print. */
function told(files: ProjectFile[], ...prints: Print[]) {
  const at = prints.at(-1)?.version?.number;
  const threads = threadsOf(project(files, ...prints), prints.filter(({ version: of }) => of?.number === at).toReversed());
  return threads.map(({ plate, tries }) => [plate ?? 0, ...tries.map(({ id }) => id)].join(' '));
}

describe('the tries before a good print', () => {
  it('are those that failed in a row, in whole or in part', () => {
    expect(told([ARM], print('a', 'failed', 1), print('b', 'partial', 2), print('c', 'success', 3))).toEqual(['0 a b c']);
    // Going back to an older version is an answer too.
    expect(told([ARM], print('a', 'failed', 2), print('b', 'success', 1))).toEqual(['0 a b']);
  });

  it('are none after another good one, nor before one that failed', () => {
    expect(told([ARM], print('a', 'failed', 1), print('b', 'success', 2), print('c', 'success', 3))).toEqual([]);
    expect(told([ARM], print('a', 'failed', 1), print('b', 'failed', 2))).toEqual([]);
    expect(told([ARM], print('a', 'success', 1))).toEqual([]);
  });

  it('are still told once the same version went well again', () => {
    expect(told([ARM], print('a', 'failed', 1), print('b', 'success', 2), print('c', 'success', 2))).toEqual(['0 a b']);
    const twice = [print('a', 'failed', 1), print('b', 'success', 2), print('c', 'failed', 2), print('d', 'success', 2)];
    expect(told([ARM], ...twice)).toEqual(['0 c d']);
  });

  it('are of the same file, whatever was printed in between', () => {
    const other = print('b', 'failed', 1, { version: { file_id: 'lid', number: 1 } });
    expect(told([ARM, LID], print('a', 'failed', 1), other, print('c', 'success', 2))).toEqual(['0 a c']);
    expect(told([ARM, LID], other, print('c', 'success', 2))).toEqual([]);
  });

  it('are not looked for once the file is gone, or was never told', () => {
    expect(told([ARM], print('a', 'failed', null), print('b', 'success', 1))).toEqual([]);
    expect(told([ARM], print('a', 'failed', null), print('b', 'success', null))).toEqual([]);
    expect(told([LID], print('a', 'failed', 1), print('b', 'success', 2))).toEqual([]);
  });

  it('are told apart plate by plate, when the prints name them', () => {
    const files = [file('arm', version(1, details({}, 2)), version(2, details({}, 2)))];
    const on = (id: string, result: Print['result'], number: number, plate: number | null) => print(id, result, number, { plate });
    const tries = [on('a', 'failed', 1, 2), on('b', 'failed', 1, 1), on('c', 'success', 2, 2), on('d', 'success', 2, 1)];
    expect(told(files, ...tries)).toEqual(['1 b d', '2 a c']);
    expect(told(files, on('a', 'failed', 1, null), on('b', 'success', 2, 2))).toEqual([]);
    expect(told(files, on('a', 'failed', 1, null), on('b', 'success', 2, null))).toEqual([]);
  });

  it('are also found for a file that says nothing of its plates', () => {
    expect(told([file('arm', version(1, null))], print('a', 'failed', 1), print('b', 'success', 1))).toEqual(['0 a b']);
  });
});

describe('what was not the same, besides the settings', () => {
  const names = (made: { file: ProjectFile; version: Version }[]) => made.map((one) => `${one.file.id} ${one.version.number}`).join();
  const between = (files: ProjectFile[], one: Print, two: Print) => swapsBetween(project(files), one, two, names).map(({ subject, before, now }) => [subject, before, now]);
  const from = (number: number) => [{ file_id: 'lid', number }];

  it('is what the file was made from, the printer and the spools', () => {
    const files = [file('arm', version(1, null, from(1)), version(2, null, from(2))), file('lid', version(1), version(2))];
    const before = print('a', 'failed', 1, { printer: 'Voron 2.4', spools: [spool('White'), spool('Black')] });
    const now = print('b', 'success', 2, { printer: 'Snapmaker U1', spools: [spool('Yellow'), spool('Yellow')] });
    expect(between(files, before, now)).toEqual([['model', 'lid 1', 'lid 2'], ['printer', 'Voron 2.4', 'Snapmaker U1'], ['filament', 'Black, White', 'Yellow']]);
  });

  it('is nothing that only one of them tells, nor the same spools in another order', () => {
    const before = print('a', 'failed', 1, { printer: 'Voron 2.4', spools: [spool('White'), spool('Black')] });
    expect(between([ARM], before, print('b', 'success', 2))).toEqual([]);
    expect(between([ARM], before, print('b', 'success', 2, { printer: 'Voron 2.4', spools: [spool('Black'), spool('White')] }))).toEqual([]);
    expect(between([LID], before, print('b', 'success', 2))).toEqual([]);
  });
});

describe('the window of the tries', () => {
  const page = new DOMWrapper(document.body);
  const window = () => page.get('[role="dialog"]');
  const text = (one: { text: () => string }) => one.text().replace(/\s+/g, ' ');
  const SETTINGS = { comparable: true, partial: false, changes: [], more: 0 };
  /** Open it from the card of the last version that was printed. */
  async function read(files: ProjectFile[], ...prints: Print[]) {
    const requests = serve(Object.fromEntries([1, 2, 3].map((n) => [`GET /projects/p1/files/arm/versions/${n}/settings`, SETTINGS])));
    const at = prints.at(-1)?.version?.number;
    const own = prints.filter(({ version: of }) => of?.number === at).toReversed();
    const plates = files[0]?.versions.find(({ number }) => number === at)?.details?.plates ?? [];
    const wrapper = mount(PrintedCard, { props: { project: project(files, ...prints), prints: own, plates }, attachTo: document.body });
    const links = wrapper.findAll('button').slice(1);
    await links[0]?.trigger('click');
    await flushPromises();
    return { requests, links: links.map(text) };
  }
  const steps = () => window().findAll('li').map((one) => one.findAll('.between h3, .between dt, .between dd, .between p, .try .head > *, .try .text > :not(.head)').map(text).filter(Boolean));

  it('shows each one in the order of time, and what changed from one to the next', async () => {
    const files = [file('arm', version(1), version(2, details({ walls: 4 })), version(3, details({ walls: 4, brim: 'outer', brim_width: 5 })))];
    const { links, requests } = await read(
      files,
      print('a', 'failed', 1, { cause: 'adhesion', notes: 'A corner lifted.', photos: ['ph1'], printer: 'Travel printer' }),
      print('b', 'partial', 2, { cause: 'adhesion', printed_at: '2026-12-21T17:30:00Z', printer: 'Voron 2.4' }),
      print('c', 'success', 3, { printed_at: '2026-12-22T17:30:00Z', printer: 'Voron 2.4' }),
    );
    expect(links).toEqual(['Good in 3 tries']);
    expect(window().get('h2').text()).toBe('From the first try to the good one');
    expect(steps()).toEqual([
      ['Failed', 'Dec 20, 2026', 'Version 1', 'Came off the plate', 'A corner lifted.'],
      ['What changed', 'Printer', 'Travel printer → Voron 2.4', 'Walls', '2 → 4', 'All the others are the same.', 'Partial', 'Dec 21, 2026', 'Version 2', 'Came off the plate'],
      ['What changed', 'Brim', 'None → Outside, 5 mm', 'All the others are the same.', 'Good', 'Dec 22, 2026', 'Version 3'],
    ]);
    expect(window().get('.photos img').attributes('alt')).toBe('Photo of Failed, Dec 20, 2026');
    // Each one with the one before it.
    expect(requests.map(({ route, query }) => `${route.split('/').at(-2)} since ${query.get('since')}`)).toEqual(['2 since 1', '3 since 2']);
    // Without any picture, there is no empty column.
    expect(window().find('.picture').exists()).toBe(false);
  });

  it('says when the file was the same, and asks nothing about it', async () => {
    const { requests } = await read([ARM], print('a', 'failed', 1, { cause: 'power' }), print('b', 'success', 1));
    expect(steps()[1]).toEqual(['What changed', 'Nothing that was written down. The file is the same.', 'Good', 'Dec 20, 2026', 'Version 1']);
    expect(requests).toEqual([]);
  });

  it('says what else changed around the same file', async () => {
    await read([ARM], print('a', 'failed', 1, { spools: [spool('Black')] }), print('b', 'success', 1, { spools: [spool('Yellow')] }));
    expect(steps()[1]).toEqual(['What changed', 'Filament', 'Black → Yellow', 'The file is the same.', 'Good', 'Dec 20, 2026', 'Version 1']);
  });

  it('claims nothing of versions that do not tell their settings', async () => {
    const { requests } = await read([file('arm', version(1, null), version(2, null))], print('a', 'failed', 1), print('b', 'success', 2));
    expect(steps()[1]?.slice(0, 2)).toEqual(['What changed', 'These versions do not tell their print settings.']);
    expect(requests).toEqual([]);
  });

  it('has one link for each plate, and the picture of that plate', async () => {
    const drawn = details({}, 2);
    drawn.plates.forEach((plate) => (plate.picture = true));
    const { links } = await read(
      [file('arm', version(1, drawn))],
      print('a', 'failed', 1, { plate: 1 }), print('b', 'failed', 1, { plate: 2 }), print('c', 'success', 1, { plate: 1 }), print('d', 'success', 1, { plate: 2 }),
    );
    expect(links).toEqual(['Plate 1: good in 2 tries', 'Plate 2: good in 2 tries']);
    expect(window().text()).toContain('arm.gcode, Plate 1');
    expect(window().findAll('.picture img').map((one) => one.attributes('src')?.split('?')[1])).toEqual(['plate=1', 'plate=1']);
  });

  it('shows the last tries first, when there were many', async () => {
    const tries = Array.from({ length: 6 }, (_, at) => print(`t${at}`, at < 5 ? 'failed' : 'success', at < 5 ? 1 : 2));
    const { requests } = await read([ARM], ...tries);
    expect(steps()).toHaveLength(4);
    // The first one on screen has nothing before it.
    expect(steps()[0]).toEqual(['Failed', 'Dec 20, 2026', 'Version 1']);
    await window().findAll('button').find((one) => one.text() === 'Show all 6 tries')?.trigger('click');
    await flushPromises();
    expect(steps()).toHaveLength(6);
    expect(window().text()).not.toContain('Show all');
    expect(requests).toHaveLength(1);
  });

  it('is nowhere for what went well at once', async () => {
    expect((await read([ARM], print('a', 'success', 1))).links).toEqual([]);
  });
});
