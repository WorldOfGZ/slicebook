import { config, DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it } from 'vitest';
import { createI18n } from 'vue-i18n';

import type { Comparison, Details, Plate, Project, ProjectFile, SettingChange, Slicing, Version } from '@/api/client';
import en from '@/locales/en.json';
import fr from '@/locales/fr.json';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import VersionDetails from '@/views/project/VersionDetails.vue';

import { EMPTY, fail, NOBODY, serve, signedIn, TAKEN } from './server';

const page = new DOMWrapper(document.body);

const SLICING: Slicing = {
  partial: false, profile: '0.20mm Standard @BBL A1M', based_on: null, first_layer: 0.25, seam: 'aligned', scarf: false, walls: 2, top_layers: 5, bottom_layers: 3,
  infill: 15, pattern: 'grid', supports: 'none', supports_manual: false, supports_angle: 30, supports_on_plate: false,
  brim: 'auto', brim_width: 5, raft: 0, extras: [], bed: 'textured', outer_wall_speed: 200, infill_speed: 270,
  filaments: [{ type: 'PLA', profile: 'Bambu PLA Basic @BBL A1M', nozzle: 220, bed: 65 }], changed: [], others: {}, objects: [],
};
/** What a G-code of Cura says: only what was changed from the profile. */
const PARTIAL: Slicing = {
  partial: true, profile: 'Jane Doe strong', scarf: false, supports_manual: false, supports_on_plate: false, extras: [], filaments: [{ nozzle: 215, bed: 50 }],
  changed: [], others: {}, objects: [],
};
const details = (slicing: Partial<Slicing> | null = {}, more: Partial<Details> = {}): Details => ({
  slicer: 'OrcaSlicer 2.5.4', printer: 'Bambu Lab A1 mini', nozzle: 0.4, layer_height: 0.2, plates: [], bed: [], personal: [], variants: [], photos: 0,
  slicing: slicing && { ...SLICING, ...slicing }, ...more,
});
const plate = (number: number, more: Partial<Plate> = {}): Plate => ({
  number, name: '', objects: [], picture: false, filaments: [], pieces: [], supports: null, stops: null, ...more,
});
const HANDS = { painted: [], varied: null };
type Painted = NonNullable<Slicing['by_hand']>['painted'][number];
const paint = (kind: Painted['kind'], names = ['hook'], mark = 'one'): Painted => ({ kind, names, mark });
const version = (number: number, its: Details): Version => ({
  number, size: 1_200_000, sha256: `hash-${number}`, sent_as: null, comment: '', created_at: '2026-12-21T18:00:00Z', author: 'owner',
  analysis: 'done', details: its, shape: null, picture: null, light: [], cost: null, side: 0, sources: [],
});

/** The last of these versions, alone or compared with the one before. */
async function show(comparing: boolean, ...its: Details[]) {
  const versions = its.map((one, at) => version(at + 1, one));
  const file: ProjectFile = { id: 'plate', name: 'hook.gcode.3mf', role: 'sliced', color: null, cleaned: true, good: null, quantity: 1, yields: 1, versions };
  const project: Project = {
    id: 'p1', title: 'Hook', description: '', status: 'active', role: 'owner', tags: [], cover: null, folder: 'hook', ...NOBODY, size: TAKEN,
    created_at: '2026-12-21T18:00:00Z', updated_at: '2026-12-21T18:00:00Z', files: [file], notes: [], photos: [], links: [], hardware: [], complete: EMPTY, made: null, planned: [], prints: [],
    members: [{ user_id: 'owner-id', username: 'owner', role: 'owner' }],
  };
  const chosen = { file, version: versions.at(-1) ?? version(1, details()) };
  const since = comparing ? versions.at(-2) : undefined;
  const wrapper = mount(VersionDetails, { props: { project, chosen, since }, global: { plugins: [router] }, attachTo: document.body });
  await flushPromises();
  return { wrapper, file, project };
}

const SETTINGS = 'GET /projects/p1/files/plate/versions/2/settings';
const change = (name: string, more: Partial<SettingChange> = {}): SettingChange => ({ name, subject: null, object: null, before: '1', after: '2', ...more });
const answer = (...changes: SettingChange[]): Comparison => ({ comparable: true, partial: false, changes, more: 0 });
/** The rows of a list, as "Walls: 4". */
const rows = (within: { element: Element }, list = 'dl > div') =>
  new DOMWrapper(within.element)
    .findAll(list).map((row) => `${row.get('dt').text()}: ${row.get('dd').text().replace(/\s+/g, ' ')}`);

beforeEach(() => {
  setActivePinia(createPinia());
  useSession().apply(signedIn());
});

describe('the settings of a print', () => {
  async function look(its: Details) {
    const { wrapper } = await show(false, its);
    const box = wrapper.get('[aria-label="Print settings"]');
    const tiles = rows(box);
    await box.get('button').trigger('click');
    await flushPromises();
    return { wrapper, box, tiles, dialog: page.get('[role="dialog"]') };
  }

  it('shows four of them, and the others in a window', async () => {
    const { wrapper, tiles, dialog } = await look(details());
    expect(tiles).toEqual(['Layer: 0.2 mm', 'Walls: 2', 'Infill: 15% grid', 'Supports: No']);
    // Not twice.
    expect(wrapper.findAll('dt').filter((one) => one.text() === 'Layer height')).toHaveLength(0);
    expect(dialog.text()).toContain('hook.gcode.3mf, v1');
    expect(dialog.text()).toContain('0.20mm Standard @BBL A1M');
    expect(dialog.findAll('h3').map((one) => one.text())).toEqual(['Layers', 'Strength', 'Hold', 'Temperatures', 'Speeds', 'Filament']);
    expect(rows(dialog)).toEqual([
      'Layer height: 0.2 mm', 'First layer: 0.25 mm', 'Seam: Aligned',
      'Walls: 2', 'Infill: 15%, grid', 'Top and bottom: 5 and 3 layers',
      'Supports: None', 'Brim: Automatic', 'Raft: None',
      'Nozzle: 220 °C', 'Bed: 65 °C, textured PEI',
      'Outer wall: 200 mm/s', 'Infill: 270 mm/s',
      'PLA: Bambu PLA Basic @BBL A1M',
    ]);
    expect(dialog.text()).not.toContain('marked');
  });

  it('says that only some objects have supports', async () => {
    // One slicer, then the other, and an object that says no more than the rest of the file.
    const objects: Slicing['objects'] = [
      { names: ['hook', 'ring'], settings: { enable_support: '1' } },
      { names: ['lid'], settings: { support_material: '1', wall_loops: '6' } },
      { names: ['box'], settings: { enable_support: '0' } },
    ];
    const { tiles, dialog } = await look(details({ objects }));
    expect(tiles).toContain('Supports: Yes on 3 objects');
    expect(rows(dialog)).toContain('Supports: On 3 objects');
  });

  it('says how all of them are held, when the whole file has supports', async () => {
    const objects = [{ names: ['hook'], settings: { enable_support: '1' } }];
    const { tiles } = await look(details({ supports: 'normal', objects }));
    expect(tiles).toContain('Supports: Yes normal');
  });

  it('says what is printed, whatever the settings are', async () => {
    // Turned on, and nothing hangs.
    const none = await look(details({ supports: 'tree' }, { plates: [plate(1, { supports: false }), plate(2)] }));
    expect(none.tiles).toContain('Supports: Yes tree, none printed');
    expect(rows(none.dialog)).toContain('Supports: Tree, 30° none printed');
    none.wrapper.unmount();
    // One of its plates is enough.
    const one = await look(details({ supports: 'tree' }, { plates: [plate(1, { supports: false }), plate(2, { supports: true })] }));
    expect(one.tiles).toContain('Supports: Yes tree');
    one.wrapper.unmount();
    // A G-code where a single object has some.
    const some = await look(details({ support_gap: 0.2 }, { plates: [plate(1, { supports: true })] }));
    expect(some.tiles).toContain('Supports: Yes on some objects');
    expect(rows(some.dialog)).toContain('Supports: On some objects');
    expect(rows(some.dialog)).toContain('Gap to the supports: 0.2 mm');
  });

  it('shows what was done by hand, and where the printer stops', async () => {
    const stops: Plate['stops'] = [
      { kind: 'pause', height: 2, message: 'Put the magnet in' }, { kind: 'pause', height: 6.4, message: null },
      { kind: 'filament', height: 4, message: null }, { kind: 'color', height: 5, message: null }, { kind: 'gcode', height: 7, message: null },
    ];
    const { tiles, dialog } = await look(
      details(
        {
          supports: 'normal', supports_manual: true, support_gap: 0.2, support_interface: 2, scarf: true, sequence: 'object', generator: 'arachne',
          holes: 0.1, outside: -0.05,
          by_hand: {
            painted: [paint('supports'), paint('supports_blocked', ['a', 'b', 'c', 'd']), paint('seam', ['hook', 'lid']), paint('fuzzy_skin', [''])],
            varied: { names: ['hook'], lowest: 0.12, highest: 0.24, mark: 'one' },
          },
          objects: [{ names: ['lid'], bottom: 0.4, top: 1.4, settings: { layer_height: '0.1' } }],
        },
        { plates: [plate(1, { supports: true, stops })] },
      ),
    );
    expect(tiles).toEqual(['Layer: 0.2 mm variable', 'Walls: 2', 'Infill: 15% grid', 'Supports: Yes normal']);
    expect(rows(dialog)).toEqual([
      'Layer height: 0.2 mm', 'Variable layers: 0.12 mm to 0.24 mm hook', 'First layer: 0.25 mm', 'Order: Object by object',
      'Seam: Aligned, scarf joint', 'Painted seam: hook, lid', 'Painted fuzzy skin: On 1 object', 'Sizes corrected: holes +0.1 mm, outside -0.05 mm',
      'Walls: 2, Arachne', 'Infill: 15%, grid', 'Top and bottom: 5 and 3 layers',
      'Supports: Normal, 30°, placed by hand', 'Supports added by hand: hook', 'Supports kept away: On 4 objects',
      'Gap to the supports: 0.2 mm, 2 interface layers', 'Brim: Automatic', 'Raft: None',
      'Nozzle: 220 °C', 'Bed: 65 °C, textured PEI', 'Outer wall: 200 mm/s', 'Infill: 270 mm/s',
      'Pause: at 2 mm (Put the magnet in), at 6.4 mm', 'Colour change: at 5 mm', 'Filament change: at 4 mm', 'G-code added: at 7 mm',
      'PLA: Bambu PLA Basic @BBL A1M', 'layer_height: 0.1',
    ]);
    expect(dialog.text()).toContain('During the print');
    expect(dialog.text()).toContain('from 0.4 mm to 1.4 mm high');
  });

  it('counts the supports that Cura prints because they are painted, although they are off', async () => {
    const own = [{ names: ['hook'], settings: { support_enable: 'True' } }];
    const { tiles, dialog } = await look(details({ objects: own, by_hand: { ...HANDS, painted: [paint('supports', ['hook', 'lid'])] } }));
    expect(tiles).toContain('Supports: Yes on 2 objects');
    expect(rows(dialog)).toContain('Supports: On 2 objects');
    expect(rows(dialog)).toContain('Supports added by hand: hook, lid');
    // One that keeps them away adds none.
    const away = await look(details({ by_hand: { ...HANDS, painted: [paint('supports_blocked')] } }));
    expect(away.tiles).toContain('Supports: No');
  });

  it('warns that painted supports are not printed while they are turned off, and says on which plate it stops', async () => {
    const stops: Plate['stops'] = [{ kind: 'pause', height: 3, message: null }];
    const { tiles, dialog } = await look(
      details({ by_hand: { ...HANDS, painted: [paint('supports_ignored')] } }, { plates: [plate(1, { stops: [] }), plate(2, { stops })] }),
    );
    expect(tiles).toContain('Supports: No');
    expect(rows(dialog)).toContain('Supports added by hand: hook Not printed: supports are turned off');
    expect(rows(dialog)).toContain('Pause: at 3 mm on plate 2');
  });

  it('marks what departs from the profile, and keeps the names that nobody translated', async () => {
    const { box, tiles, dialog } = await look(
      details({
        profile: 'Strong', based_on: '0.20mm Standard @BBL A1M', walls: 4, infill: 40, pattern: 'gyroid', changed: ['walls', 'infill', 'ironing'], extras: ['ironing'],
        supports: 'tree', supports_manual: true, supports_on_plate: true, brim: 'outer', brim_width: 8, raft: 2, bed: null,
        filaments: [{ type: 'PLA', profile: 'Black', nozzle: 220, bed: 65 }, { type: null, profile: null, nozzle: 240, bed: 0 }],
        others: { travel_speed: '650', machine_start_gcode: null },
        objects: [{ names: ['ring', 'hook'], settings: { wall_loops: '6' } }],
      }),
    );
    expect(tiles).toEqual(['Layer: 0.2 mm', 'Walls: 4', 'Infill: 40% gyroid', 'Supports: Yes tree']);
    expect(box.text()).toContain('2 objects have settings of their own');
    expect(dialog.text()).toContain('From 0.20mm Standard @BBL A1M');
    expect(dialog.text()).toContain('marked as changed');
    const said = rows(dialog);
    expect(said.filter((one) => one.includes(': changed'))).toEqual(['Ironing: changed Yes', 'Walls: changed 4', 'Infill: changed 40%, gyroid']);
    expect(said).toContain('Supports: Tree, 30°, placed by hand, from the bed only');
    expect(said).toContain('Brim: Outside, 8 mm');
    expect(said).toContain('Raft: 2 layers');
    expect(said).toContain('Nozzle: 220 °C and 240 °C');
    expect(said).toContain('Bed: 65 °C and not heated');
    expect(said).toContain('PLA: Black 220 °C, bed 65 °C');
    expect(said).toContain('Filament: Unknown 240 °C, bed not heated');
    expect(said).toContain('travel_speed: 650');
    expect(said).toContain('machine_start_gcode: not shown here');
    expect(dialog.get('[aria-label="ring, hook"]').text()).toContain('Only for some objects');
    expect(said).toContain('wall_loops: 6');
  });

  it('says what the file does not tell, and nothing more', async () => {
    const nothing = Object.fromEntries(Object.entries(SLICING).map(([name, value]) => [name, Array.isArray(value) || typeof value === 'boolean' ? value : null]));
    const { tiles, dialog } = await look(details({ ...nothing, filaments: [], others: {} }, { layer_height: null }));
    expect(tiles).toEqual(['Layer: -', 'Walls: -', 'Infill: -', 'Supports: -']);
    expect(rows(dialog)).toEqual([]);
    expect(dialog.text()).not.toContain('Profile');
  });

  it('keeps the word of a slicer that is newer than Slicebook, and no pattern of nothing', async () => {
    const { dialog, tiles } = await look(details({ infill: 0, seam: 'spiral-of-the-future', pattern: 'moebius' }));
    expect(tiles).toContain('Infill: 0%');
    expect(rows(dialog)).toContain('Seam: spiral-of-the-future');
    expect(rows(dialog)).toContain('Infill: 0%');
  });

  it('speaks the language of the interface', async () => {
    config.global.plugins = [createI18n({ legacy: false, locale: 'fr', messages: { en, fr } })];
    const { wrapper } = await show(false, details({ supports: 'normal', pattern: 'tri-hexagon' }));
    const box = wrapper.get('[aria-label="Réglages d\'impression"]');
    expect(rows(box)).toEqual(['Couche: 0,2 mm', 'Parois: 2', 'Remplissage: 15 % tri-hexagone', 'Supports: Oui normaux']);
  });

  it('says in French what was done by hand', async () => {
    config.global.plugins = [createI18n({ legacy: false, locale: 'fr', messages: { en, fr } })];
    const varied = { names: ['hook'], lowest: 0.12, highest: 0.24, mark: 'one' };
    const { wrapper } = await show(
      false,
      details({ holes: 0.1, by_hand: { painted: [paint('supports_ignored')], varied } }, { plates: [plate(1, { stops: [{ kind: 'pause', height: 2.4, message: null }] })] }),
    );
    await wrapper.get('[aria-label="Réglages d\'impression"] button').trigger('click');
    await flushPromises();
    const said = rows(page.get('[role="dialog"]')).join('\n');
    expect(said).toContain('0,12 mm');
    expect(said).toContain('+0,1 mm');
    expect(said).toContain('2,4 mm');
    // Nothing is left in English, nor without a text.
    expect(said).not.toMatch(/slicing\.|by hand|variable layers|Pause at/i);
  });

  describe('of Cura', () => {
    const cura = (slicing: Partial<Slicing>, more: Partial<Details> = {}): Details => ({ ...details(null, more), slicer: 'Cura 5.14.1', slicing: { ...PARTIAL, ...slicing } });

    it('says that a G-code does not tell everything, and guesses nothing', async () => {
      const its = { walls: 4, infill: 35, pattern: 'lines', supports: 'on' as const, brim: 'on', brim_width: 6, raft: 0, extras: ['adaptive_layers'], changed: ['walls'] };
      const { tiles, dialog } = await look(cura(its, { plates: [plate(1, { supports: true })] }));
      expect(tiles).toEqual(['Layer: 0.2 mm variable', 'Walls: 4', 'Infill: 35% lines', 'Supports: Yes']);
      expect(rows(dialog)).toEqual([
        'Layer height: 0.2 mm', 'Adaptive layers: Yes', 'Walls: changed 4', 'Infill: 35%, lines', 'Supports: Yes', 'Brim: Yes, 6 mm', 'Raft: None',
        'Nozzle: 215 °C', 'Bed: 50 °C',
      ]);
      expect(dialog.text()).toContain('Jane Doe strong');
      expect(dialog.text()).toContain('Cura only writes what was changed');
    });

    it('says so when nothing was changed too, and what the movements show', async () => {
      const { tiles, dialog } = await look(cura({ profile: null }, { plates: [plate(1, { supports: false })] }));
      expect(tiles).toEqual(['Layer: 0.2 mm', 'Walls: -', 'Infill: -', 'Supports: No']);
      expect(rows(dialog)).toEqual(['Layer height: 0.2 mm', 'Supports: None', 'Nozzle: 215 °C', 'Bed: 50 °C']);
      expect(dialog.text()).not.toContain('Profile');
      expect(dialog.text()).toContain('Cura only writes what was changed');
    });

    it('gives the thickness of the walls when nobody chose how many there are', async () => {
      const { tiles, dialog } = await look(cura({ wall_thickness: 1.2, shell_thickness: 0, pattern: 'cross_3d', brim_width: 5 }));
      expect(tiles).toEqual(['Layer: 0.2 mm', 'Walls: 1.2 mm', 'Infill: 3D cross', 'Supports: -']);
      expect(rows(dialog)).toEqual([
        'Layer height: 0.2 mm', 'Walls: 1.2 mm', 'Infill: 3D cross', 'Top and bottom: 0 mm', 'Brim: 5 mm', 'Nozzle: 215 °C', 'Bed: 50 °C',
      ]);
    });

    it.each([
      [{ top_layers: 5 }, '5 layers at the top'],
      [{ bottom_layers: 1, shell_thickness: 0.8 }, '1 layer at the bottom, 0.8 mm'],
    ])('tells the top from the bottom when only one was changed: %o', async (its, said) => {
      expect(rows((await look(cura(its))).dialog)).toContain(`Top and bottom: ${said}`);
    });

    it('counts the objects that have supports for themselves', async () => {
      const objects = [{ names: ['tee'], settings: { support_enable: 'True' } }, { names: ['lid'], settings: { support_enable: 'False' } }];
      expect((await look(details({ objects }))).tiles).toContain('Supports: Yes on 1 object');
    });
  });

  it('leaves a file that says little as it was', async () => {
    const { wrapper } = await show(false, details(null));
    expect(wrapper.find('[aria-label="Print settings"]').exists()).toBe(false);
    expect(wrapper.findAll('dl')).toHaveLength(1);
    expect(rows(wrapper)).toContain('Layer height: 0.2 mm');
  });
});

describe('two versions of a print', () => {
  const area = (wrapper: { element: Element }) => new DOMWrapper(wrapper.element).get('[aria-label="Settings that change"]');

  it('that only differ by their infill only show it', async () => {
    const requests = serve({ [SETTINGS]: answer(change('sparse_infill_density', { subject: 'infill', before: '15%', after: '25%' })) });
    const { wrapper } = await show(true, details(), details({ infill: 25 }));
    expect(requests).toHaveLength(1);
    expect(rows(area(wrapper))).toEqual(['Infill: 15% → 25%']);
    expect(area(wrapper).get('[role="status"]').text()).toBe('All the others are the same.');
    expect(area(wrapper).find('details').exists()).toBe(false);
    expect(rows(wrapper)).not.toContain('Layer height: unchanged');
  });

  it('show each setting that has a word, then the others as the slicer writes them', async () => {
    serve({
      [SETTINGS]: {
        ...answer(
          change('brim_width', { subject: 'brim', before: '5', after: '8' }),
          change('wall_loops', { subject: 'walls' }),
          change('travel_speed', { before: '', after: '650' }),
          change('machine_start_gcode', { before: null, after: null }),
          change('wall_loops', { object: 'hook', before: '2', after: '6' }),
          change('layer_height', { object: 'hook', bottom: 0.4, top: 12.5, before: '0.2', after: '0.1' }),
          change('layer_height', { object: '', top: 3, before: '0.2', after: '0.1' }),
        ),
        more: 3,
      },
    });
    const { wrapper } = await show(
      true,
      details({ outer_wall_speed: 120, profile: null, filaments: [{ type: 'PLA' }, {}] }),
      details({ walls: 4, extras: ['ironing'], supports: 'tree', pattern: 'gyroid' }, { layer_height: 0.28 }),
    );
    const known = rows(area(wrapper).get('dl'), ':scope > div');
    expect(known).toEqual([
      'Profile: - → 0.20mm Standard @BBL A1M', 'Layer height: 0.2 mm → 0.28 mm', 'Ironing: No → Yes', 'Walls: 2 → 4', 'Infill: 15%, grid → 15%, gyroid',
      'Supports: None → Tree, 30°', 'Nozzle: - → 220 °C', 'Bed: textured PEI → 65 °C, textured PEI', 'Outer wall speed: 120 mm/s → 200 mm/s',
      'Filament: PLA and Unknown → Bambu PLA Basic @BBL A1M',
    ]);
    const rest = area(wrapper).get('details');
    expect(rest.attributes('open')).toBeUndefined();
    expect(rest.get('summary').text()).toBe('9 other settings change too');
    expect(rows(rest)).toEqual([
      'brim_width: 5 → 8', 'travel_speed: - → 650', 'machine_start_gcode: not shown here', 'wall_loops for hook: 2 → 6',
      'layer_height for hook, from 0.4 mm to 12.5 mm high: 0.2 → 0.1', 'layer_height from 0 mm to 3 mm high: 0.2 → 0.1',
    ]);
    expect(rest.text()).toContain('And 3 more.');
    expect(area(wrapper).get('[role="status"]').text()).toBe('');
  });

  it.each([
    ['of the whole file', { supports: 'normal' as const }, 'Supports: None → Normal, 30°'],
    ['of one object', { objects: [{ names: ['hook'], settings: { enable_support: '1' } }] }, 'Supports: None → On 1 object'],
  ])('say that the supports %s were turned on', async (_, held, said) => {
    serve({ [SETTINGS]: answer(change('enable_support', { subject: 'supports', before: '0', after: '1' })) });
    const { wrapper } = await show(true, details(), details(held));
    expect(rows(area(wrapper).get('dl'), ':scope > div')).toEqual([said]);
    // Not twice.
    expect(area(wrapper).find('details').exists()).toBe(false);
  });

  describe('done by hand', () => {
    const compare = async (before: Details, now: Details) => {
      serve({ [SETTINGS]: answer() });
      const { wrapper } = await show(true, before, now);
      const list = area(wrapper).find('dl');
      return list.exists() ? rows(list, ':scope > div') : [];
    };
    const by = (...painted: Painted[]) => details({ supports: 'normal', by_hand: { ...HANDS, painted } });
    const stopped = (height: number | undefined, slicing: Partial<Slicing> = {}) =>
      details(slicing, { plates: [plate(1, { stops: height === undefined ? [] : [{ kind: 'pause', height, message: null }] })] });

    it.each([
      ['added', by(), by(paint('supports')), ['Supports added by hand: - → hook']],
      ['taken away', by(paint('seam')), by(), ['Painted seam: hook → -']],
      ['on another object', by(paint('seam')), by(paint('seam', ['lid'])), ['Painted seam: hook → lid']],
      ['elsewhere on the same one', by(paint('supports')), by(paint('supports', ['hook'], 'two')), ['Supports added by hand: hook → hook, done in another way']],
      ['the same', by(paint('supports')), by(paint('supports')), []],
      [
        'printed on one object, and not on another', by(paint('supports'), paint('supports_ignored', ['lid'])),
        by(paint('supports', ['hook'], 'two'), paint('supports_ignored', ['lid'])), ['Supports added by hand: hook, lid → hook, lid, done in another way'],
      ],
      // Without the project, nobody knows.
      ['unknown before', details({ supports: 'normal' }), by(paint('supports')), []],
      ['a pause added', stopped(undefined), stopped(2.4), ['Pause: - → at 2.4 mm']],
      ['a pause moved', stopped(2), stopped(2.4), ['Pause: at 2 mm → at 2.4 mm']],
      ['a pause that nobody told before', details(), stopped(2.4), []],
      ['an order that nobody told before', details(), details({ sequence: 'object', support_gap: 0.2 }), []],
      ['another order', details({ sequence: 'layer' }), details({ sequence: 'object' }), ['Order: Layer by layer → Object by object']],
      [
        'layers of another height', details({ by_hand: HANDS }),
        details({ by_hand: { ...HANDS, varied: { names: ['hook'], lowest: 0.12, highest: 0.24, mark: 'one' } } }), ['Variable layers: - → 0.12 mm to 0.24 mm'],
      ],
    ])('%s', async (_, before, now, said) => {
      expect(await compare(before, now)).toEqual(said);
    });
  });

  describe('of Cura', () => {
    const cura = (slicing: Partial<Slicing>, ...plates: Plate[]): Details => ({ ...details(null, { plates }), slicing: { ...PARTIAL, ...slicing } });
    const [held, bare] = [plate(1, { supports: true, stops: [] }), plate(1, { supports: false, stops: [] })];
    const whole = (more: Partial<Slicing> = {}) =>
      details({ profile: 'Jane Doe strong', filaments: [{ type: 'PLA', profile: 'Generic PLA', nozzle: 215, bed: 50 }], ...more });
    const compare = async (before: Details, now: Details) => {
      serve({ [SETTINGS]: { ...answer(), partial: true } });
      const { wrapper } = await show(true, before, now);
      const list = area(wrapper).find('dl');
      return list.exists() ? rows(list, ':scope > div') : [];
    };

    it.each([
      // One leaves out what it did not change.
      ['another number of walls', cura({}, bare), cura({ walls: 4, changed: ['walls'] }, bare), ['Walls: as the profile → 4']],
      ['ironing', cura({ extras: ['ironing'], changed: ['ironing'] }, bare), cura({}, bare), ['Ironing: Yes → as the profile']],
      ['supports', cura({}, bare), cura({ supports: 'on', changed: ['supports'] }, held), ['Supports: None → Yes']],
      ['a pause', cura({}, bare), cura({}, plate(1, { supports: false, stops: [{ kind: 'pause', height: 2.4, message: null }] })), ['Pause: - → at 2.4 mm']],
      // A script told it, and nobody changed it.
      ['a first layer that one of them does not tell', cura({}, bare), cura({ first_layer: 0.2, filaments: [{ type: 'PLA', nozzle: 215, bed: 50 }] }, bare), []],
      ['a name that one of them does not tell', cura({ profile: null }, bare), cura({}, bare), []],
      // The other file tells everything.
      ['the kind of supports that only a project tells', whole({ supports: 'tree' }), cura({ supports: 'on', brim: 'on', brim_width: 5 }, held), []],
      ['what a G-code leaves out', whole({ walls: 6, extras: ['ironing'] }), cura({}, bare), []],
      ['a thickness and a number', whole(), cura({ wall_thickness: 1.2, top_layers: 5 }), []],
      ['another infill', whole(), cura({ infill: 35 }), ['Infill: 15% → 35%']],
      ['a pattern', whole(), cura({ infill: 15, pattern: 'gyroid' }), ['Infill: 15%, grid → 15%, gyroid']],
      ['supports from the bed only', whole({ supports: 'normal', supports_on_plate: true }), cura({ supports: 'on' }, held), []],
      ['supports that a project does not have', whole(), cura({ supports: 'on' }, held), ['Supports: None → Yes']],
      ['another material', whole(), cura({ filaments: [{ type: 'PETG', nozzle: 215, bed: 50 }] }), ['Filament: PLA → PETG']],
      ['ironing that a project does not have', whole(), cura({ extras: ['ironing'], changed: ['ironing'] }), ['Ironing: No → Yes']],
    ])('%s', async (_, before, now, said) => {
      expect(await compare(before, now)).toEqual(said);
    });

    it('name the profile for what one of them did not change', async () => {
      const retraction = change('retraction_amount', { before: '', after: '5' });
      serve({ [SETTINGS]: { ...answer(retraction, change('skin_angles', { before: '[45]', after: '' })), partial: true } });
      const { wrapper } = await show(true, cura({}), cura({}));
      expect(rows(area(wrapper).get('details'))).toEqual(['retraction_amount: as the profile → 5', 'skin_angles: [45] → as the profile']);
    });
  });

  it('open the others at once when there is nothing else', async () => {
    serve({ [SETTINGS]: answer(change('travel_speed')) });
    const { wrapper } = await show(true, details(), details());
    expect(area(wrapper).get('details').attributes('open')).toBeDefined();
    expect(area(wrapper).get('summary').text()).toBe('1 setting changes');
  });

  it.each([
    ['are said to be the same when all of them are', answer(), 'All the print settings are the same.'],
    ['are not said to be the same when nobody could look', { comparable: false, changes: [], more: 0 }, 'could not be compared'],
    ['nor when the server does not answer', fail(500, 'internal'), 'could not be compared'],
  ])('%s', async (_, reply, said) => {
    serve({ [SETTINGS]: reply });
    const { wrapper } = await show(true, details(), details());
    expect(area(wrapper).find('h3').exists()).toBe(false);
    expect(area(wrapper).get('[role="status"]').text()).toContain(said);
  });

  it('wait for the server, and forget an answer that comes too late', async () => {
    let give: ((value: Comparison) => void) | undefined;
    serve({
      [SETTINGS]: () => new Promise<Comparison>((done) => (give = done)),
      'GET /projects/p1/files/plate/versions/3/settings': answer(),
    });
    const three = [details(), details({ walls: 3 }), details({ walls: 3 })];
    const { wrapper, project, file } = await show(true, ...three.slice(0, 2));
    expect(area(wrapper).get('[role="status"]').text()).toContain('Reading');
    const versions = three.map((one, at) => version(at + 1, one));
    const longer = { ...file, versions };
    await wrapper.setProps({ project: { ...project, files: [longer] }, chosen: { file: longer, version: versions.at(-1) ?? version(1, details()) }, since: versions.at(-2) });
    await flushPromises();
    give?.(answer(change('late')));
    await flushPromises();
    expect(area(wrapper).get('[role="status"]').text()).toBe('All the print settings are the same.');
  });

  it('are not compared when one of them says nothing of its settings', async () => {
    const requests = serve({});
    const { wrapper } = await show(true, details(null, { layer_height: 0.28 }), details());
    expect(requests).toEqual([]);
    expect(rows(wrapper)).toContain('Layer height: 0.28 mm → 0.2 mm');
  });
});
