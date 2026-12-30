import { useI18n } from 'vue-i18n';

import type { Details, Loaded, Slicing } from '@/api/client';
import { useMeasures } from '@/i18n/format';

/** A setting in words. Its parts are what may change apart from the rest: "15%", "grid". */
export interface Setting {
  /** What it is about, as the server says it of what departs from a profile. */
  subject: string;
  name: string;
  parts: string[];
  /** What to add about it, in small. */
  more?: string;
}
export interface Group {
  title: string;
  settings: Setting[];
}
/** The same setting before and after. */
export interface Change {
  subject: string;
  name: string;
  now: string;
  before: string;
}
type Part = string | false | null | undefined;

const EXTRAS = new Set(['ironing', 'fuzzy_skin', 'spiral']);
/** What turns supports on, for OrcaSlicer and its family, then for PrusaSlicer. */
const HOLDING = ['enable_support', 'support_material'];
/** Objects that have supports while the others do not: how many. */
const heldAlone = ({ supports, objects }: Slicing) =>
  supports === 'none'
    ? objects.filter(({ settings }) => HOLDING.some((name) => settings[name] === '1')).flatMap(({ names }) => names).length
    : 0;

/** The settings of a sliced file, in the words of the interface. */
export function useSlicing() {
  const { t, te } = useI18n();
  const { celsius, degrees, millimetres, percent, speed, together } = useMeasures();

  /** A word that a newer slicer has invented stays as it is. */
  const word = (kind: string, value: string) => {
    const key = `slicing.${kind}_${value.replaceAll('-', '_')}`;
    return te(key) ? t(key) : value;
  };
  const known = (value: number | null | undefined): value is number => value !== null && value !== undefined;
  const setting = (subject: string, ...parts: Part[]): Setting[] => {
    const told = parts.filter((part): part is string => !!part);
    const name = subject === 'layer_height' ? t('files.layer_height') : t(`slicing.${subject}`);
    return told.length ? [{ subject, name, parts: told }] : [];
  };
  /** Each value once, for filaments that are not printed alike. */
  const all = (values: (number | null | undefined)[], write: (value: number) => string) =>
    together([...new Set(values.filter(known).map(write))]);
  const heat = (value: number) => (value ? celsius(value) : t('slicing.bed_cold'));

  function supports(its: Slicing): Part[] {
    const { supports: kind, supports_angle: angle, supports_manual: manual, supports_on_plate: low } = its;
    if (!kind) return [];
    const alone = heldAlone(its);
    if (alone) return [t('slicing.supports_objects', alone)];
    if (kind === 'none') return [t('slicing.supports_none')];
    return [
      t(`slicing.supports_${kind}`),
      !!angle && degrees(angle),
      manual && t('slicing.supports_manual'),
      low && t('slicing.supports_on_plate'),
    ];
  }

  function brim({ brim: kind, brim_width: width }: Slicing): Part[] {
    // The slicer chooses the width of an automatic one.
    const wide = kind && !['auto', 'none'].includes(kind) && !!width;
    return [kind && word('brim', kind), wide && millimetres(width)];
  }

  function filaments({ filaments: loaded }: Slicing): Setting[] {
    // Alone, its temperatures are above.
    const several = loaded.length > 1;
    return loaded.map(({ type, profile, nozzle, bed }) => ({
      subject: 'filament',
      name: type ?? t('slicing.filament'),
      parts: [profile ?? t('slicing.filament_unknown')],
      more: several && known(nozzle) && known(bed) ? heats({ nozzle, bed }) : undefined,
    }));
  }

  /** The four that a print is known by. Always the same, even when the file does not tell. */
  function essentials({ layer_height: layer, slicing }: Details): { name: string; value: string; more?: string }[] {
    const { walls, infill, pattern, supports: kind } = slicing ?? {};
    const alone = slicing ? heldAlone(slicing) : 0;
    const held = kind && kind !== 'none';
    return [
      { name: t('slicing.layer'), value: known(layer) ? millimetres(layer) : '-' },
      { name: t('slicing.walls'), value: known(walls) ? String(walls) : '-' },
      {
        name: t('slicing.infill'),
        value: known(infill) ? percent(infill) : '-',
        // Without any infill, its pattern is nowhere.
        more: infill && pattern ? word('pattern', pattern) : undefined,
      },
      {
        name: t('slicing.supports'),
        value: kind ? t(held || alone ? 'slicing.yes' : 'slicing.no') : '-',
        more: alone ? t('slicing.tile_objects', alone) : held ? t(`slicing.tile_${kind}`) : undefined,
      },
    ];
  }

  /** Those that someone checks before printing again, in few words. What the file does not tell is left out. */
  function reminders(details: Details): { name: string; value: string }[] {
    const { slicing: its } = details;
    const more = (value: string, detail?: string) => (detail ? `${value} ${detail}` : value);
    const heats = its && [all(its.filaments.map(({ nozzle }) => nozzle), celsius), all(its.filaments.map(({ bed }) => bed), heat)];
    const width = its && brim(its).filter((part): part is string => !!part);
    return [
      ...essentials(details).map(({ name, value, more: detail }) => ({ name, value: more(value, detail) })),
      { name: t('slicing.brim'), value: width?.at(-1) ?? '-' },
      { name: t('reprint.heats'), value: heats?.every(Boolean) ? heats.join(' / ') : '-' },
    ].filter(({ value }) => value !== '-');
  }

  function groups({ layer_height: layer, slicing: its }: Details): Group[] {
    if (!its) return [];
    const { infill, pattern, top_layers: top, bottom_layers: bottom, raft, bed } = its;
    const heats = all(its.filaments.map((one) => one.bed), heat);
    return [
      {
        title: t('slicing.group_layers'),
        settings: [
          ...setting('layer_height', known(layer) && millimetres(layer)),
          ...setting('first_layer', known(its.first_layer) && millimetres(its.first_layer)),
          ...setting('seam', its.seam && word('seam', its.seam)),
          ...its.extras.flatMap((name) => setting(name, t('slicing.yes'))),
        ],
      },
      {
        title: t('slicing.group_strength'),
        settings: [
          ...setting('walls', known(its.walls) && String(its.walls)),
          ...setting('infill', known(infill) && percent(infill), infill !== 0 && pattern && word('pattern', pattern)),
          ...setting('shells', known(top) && known(bottom) && t('slicing.shells_of', { top, bottom })),
        ],
      },
      {
        title: t('slicing.group_hold'),
        settings: [
          ...setting('supports', ...supports(its)),
          ...setting('brim', ...brim(its)),
          ...setting('raft', known(raft) && (raft ? t('slicing.layers', raft) : t('slicing.raft_none'))),
        ],
      },
      {
        title: t('slicing.group_heat'),
        settings: [
          ...setting('nozzle', all(its.filaments.map(({ nozzle }) => nozzle), celsius)),
          ...setting('bed', heats, bed && word('bed', bed)),
        ],
      },
      {
        title: t('slicing.group_speed'),
        settings: [
          ...setting('outer_wall_speed', known(its.outer_wall_speed) && speed(its.outer_wall_speed)),
          ...setting('infill_speed', known(its.infill_speed) && speed(its.infill_speed)),
        ],
      },
      { title: t('slicing.filament'), settings: filaments(its) },
    ].filter(({ settings }) => settings.length);
  }

  /** On one line each: the profile, then every setting but the filaments, which are one. */
  function lines(details: Details): Map<string, Setting> {
    const loaded = details.slicing?.filaments.map(({ profile, type }) => profile ?? type ?? t('slicing.filament_unknown'));
    const found = [
      ...setting('profile', details.slicing?.profile),
      ...groups(details).flatMap(({ settings }) => settings).filter(({ subject }) => subject !== 'filament'),
      ...setting('filament', together(loaded ?? [])),
    ];
    return new Map(found.map((one) => [one.subject, one]));
  }

  /** Of one filament, on one line: "245 C, bed 70 C". */
  const heats = ({ nozzle, bed }: Pick<Loaded, 'nozzle' | 'bed'>) =>
    known(nozzle) && known(bed) ? t('slicing.with_bed', { nozzle: celsius(nozzle), bed: heat(bed) }) : celsius(nozzle ?? 0);
  const surface = (value: string) => word('bed', value);

  /** What changed among them. What stays the same at the end of a line is not said again. */
  function changes(details: Details, previous: Details): Change[] {
    const [now, before] = [lines(details), lines(previous)];
    // Some are only told when they are on.
    const none = (subject: string) => (EXTRAS.has(subject) ? t('slicing.no') : '-');
    return [...new Set([...now.keys(), ...before.keys()])].flatMap((subject) => {
      const [after, old] = [[...(now.get(subject)?.parts ?? [])], [...(before.get(subject)?.parts ?? [])]];
      if (after.join() === old.join()) return [];
      while (after.length === old.length && after.length > 1 && after.at(-1) === old.at(-1)) {
        after.pop();
        old.pop();
      }
      // Out of its group, a speed needs its whole name.
      const whole = `slicing.change_${subject}`;
      const name = te(whole) ? t(whole) : (now.get(subject) ?? before.get(subject))?.name;
      return [{ subject, name: name ?? subject, now: after.join(', ') || none(subject), before: old.join(', ') || none(subject) }];
    });
  }

  return { essentials, reminders, groups, changes, heats, surface };
}
