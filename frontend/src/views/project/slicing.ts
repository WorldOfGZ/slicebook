import { useI18n } from 'vue-i18n';

import type { Details, Loaded, Plate, Slicing } from '@/api/client';
import { useMeasures } from '@/i18n/format';

/** A setting in words. Its parts are what may change apart from the rest: "15%", "grid". */
export interface Setting {
  /** What it is about, as the server says it of what departs from a profile. */
  subject: string;
  name: string;
  parts: string[];
  /** What to add about it, in small. */
  more?: string;
  /** Not the same once it was done in another way, which its words do not say. */
  mark?: string;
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

const EXTRAS = new Set(['ironing', 'fuzzy_skin', 'spiral', 'adaptive_layers']);
/** These say nothing about a version that does not tell them, or that has no use for them. */
const PAIRED = new Set(['sequence', 'support_gap']);
/** As many objects as a line can name. */
const NAMED = 3;
/** What turns supports on, for OrcaSlicer and its family, for PrusaSlicer, then for Cura. */
const HOLDING = ['enable_support', 'support_material', 'support_enable'];
const ON = new Set<string | null | undefined>(['1', 'True']);
/** Objects that have supports while the others do not: how many. Cura also prints those that are painted while supports are off. */
function heldAlone({ supports, objects, by_hand: hand }: Slicing): number {
  if (supports !== 'none') return 0;
  const chosen = objects.filter(({ settings }) => HOLDING.some((name) => ON.has(settings[name]))).flatMap(({ names }) => names);
  const added = (hand?.painted ?? []).filter(({ kind }) => kind === 'supports').flatMap(({ names }) => names);
  return chosen.length + added.filter((name) => !chosen.includes(name)).length;
}
/** What is really printed, once the file is sliced. */
const printed = (plates: Plate[]) => {
  const told = plates.map(({ supports }) => supports).filter((one) => typeof one === 'boolean');
  return told.length ? told.includes(true) : undefined;
};

/**
 * A file that tells everything, as if it told no more than another one: a G-code of Cura only has
 * what was changed from its profile, and what it leaves out is no difference between the two.
 */
function asLittle(whole: Slicing, less: Slicing): Slicing {
  const told = Object.entries(less).filter(([, value]) => value !== null && value !== undefined);
  const kept = new Set(told.map(([name]) => name));
  const named = less.filaments.some(({ profile }) => profile);
  const vague = (value: string | null | undefined, other: string | null | undefined) => (value === 'on' && other !== 'none' ? 'on' : other);
  return {
    ...(Object.fromEntries(Object.entries(whole).map(([name, value]) => [name, kept.has(name) ? value : null])) as Slicing),
    supports: kept.has('supports') ? (vague(less.supports, whole.supports) as Slicing['supports']) : null,
    supports_on_plate: less.supports_on_plate,
    brim: kept.has('brim') ? vague(less.brim, whole.brim) : null,
    filaments: whole.filaments.map((one) => ({ ...one, profile: named ? one.profile : null })),
  };
}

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
  const signed = (value: number) => `${value > 0 ? '+' : ''}${millimetres(value)}`;
  /** Some objects, by their names while there are few of them. */
  const objects = (names: string[]) =>
    names.length > NAMED || names.includes('') ? t('slicing.supports_objects', names.length) : names.join(', ');
  const between = ({ bottom, top }: { bottom?: number | null; top?: number | null }) =>
    known(top) ? t('slicing.between', { bottom: millimetres(bottom ?? 0), top: millimetres(top) }) : '';

  function supports(its: Slicing, plates: Plate[]): Part[] {
    const { supports: kind, supports_angle: angle, supports_manual: manual, supports_on_plate: low } = its;
    if (!kind) return printed(plates) === false ? [t('slicing.supports_none')] : [];
    const alone = heldAlone(its);
    if (alone) return [t('slicing.supports_objects', alone)];
    // A G-code does not say which objects have some, and it holds them.
    if (kind === 'none') return [t(printed(plates) ? 'slicing.supports_some' : 'slicing.supports_none')];
    return [
      t(`slicing.supports_${kind}`),
      !!angle && degrees(angle),
      manual && t('slicing.supports_manual'),
      low && t('slicing.supports_on_plate'),
    ];
  }
  /** Turned on, and yet there is none: nothing hangs, or nobody said where. */
  const unused = ({ slicing, plates }: Details) =>
    !!slicing?.supports && slicing.supports !== 'none' && printed(plates) === false;

  /** What was painted on objects, or placed on them. Supports that are turned off are not printed. */
  function painted({ by_hand: hand }: Slicing, ...kinds: string[]): Setting[] {
    return (hand?.painted ?? [])
      .filter(({ kind }) => kinds.includes(kind))
      .map(({ kind, names, mark }) => {
        const off = kind === 'supports_ignored';
        const subject = `hand_${off ? 'supports' : kind}`;
        return { subject, name: t(`slicing.${subject}`), parts: [objects(names)], more: off ? t('slicing.hand_off') : undefined, mark };
      });
  }

  /** Layers that follow the shape, on some objects. */
  function varied({ by_hand: hand }: Slicing): Setting[] {
    if (!hand?.varied) return [];
    const { names, lowest, highest, mark } = hand.varied;
    const range = t('slicing.range', { lowest: millimetres(lowest), highest: millimetres(highest) });
    return [{ subject: 'varied', name: t('slicing.varied'), parts: [range], more: objects(names), mark }];
  }

  /** Where the printer stops or changes something, as someone asked. */
  function stops(plates: Plate[]): Setting[] {
    const each = plates.flatMap(({ number, stops: told }) => (told ?? []).map((stop) => ({ ...stop, number })));
    return (['pause', 'color', 'filament', 'gcode'] as const).flatMap((kind) =>
      setting(
        `stop_${kind}`,
        ...each.filter((one) => one.kind === kind).map(({ height, message, number }) => {
          const at = t(plates.length > 1 ? 'slicing.at_on_plate' : 'slicing.at', { height: millimetres(height), number });
          return message ? `${at} (${message})` : at;
        }),
      ),
    );
  }

  function brim({ brim: kind, brim_width: width }: Slicing): Part[] {
    // The slicer chooses the width of an automatic one.
    const wide = !['auto', 'none'].includes(kind ?? '') && !!width;
    return [kind && word('brim', kind), wide && millimetres(width)];
  }

  /** Some files only have a thickness, or one of the two. */
  const thick = (value: number | null | undefined) => known(value) && millimetres(value);
  const shells = ({ top_layers: top, bottom_layers: bottom, shell_thickness: thickness }: Slicing): Part[] =>
    known(top) && known(bottom)
      ? [t('slicing.shells_of', { top, bottom })]
      : [known(top) && t('slicing.shells_top', top), known(bottom) && t('slicing.shells_bottom', bottom), thick(thickness)];

  function filaments({ filaments: all, partial }: Slicing): Setting[] {
    const loaded = all.filter(({ type, profile }) => type || profile || !partial);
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
  function essentials(details: Details): { name: string; value: string; more?: string }[] {
    const { layer_height: layer, slicing, plates } = details;
    const { walls, wall_thickness: thickness, infill, pattern, supports: kind } = slicing ?? {};
    const alone = slicing ? heldAlone(slicing) : 0;
    const held = kind && kind !== 'none';
    const some = kind === 'none' && printed(plates);
    const how = held && [kind !== 'on' && t(`slicing.tile_${kind}`), unused(details) && t('slicing.supports_unused')].filter(Boolean).join(', ');
    return [
      {
        name: t('slicing.layer'),
        value: known(layer) ? millimetres(layer) : '-',
        more: slicing?.by_hand?.varied || slicing?.extras.includes('adaptive_layers') ? t('slicing.tile_varied') : undefined,
      },
      { name: t('slicing.walls'), value: known(walls) ? String(walls) : known(thickness) ? millimetres(thickness) : '-' },
      {
        name: t('slicing.infill'),
        value: known(infill) ? percent(infill) : pattern ? word('pattern', pattern) : '-',
        // Without any infill, its pattern is nowhere.
        more: infill && pattern ? word('pattern', pattern) : undefined,
      },
      {
        name: t('slicing.supports'),
        value: kind || printed(plates) === false ? t(held || alone || some ? 'slicing.yes' : 'slicing.no') : '-',
        more: alone ? t('slicing.tile_objects', alone) : some ? t('slicing.tile_some') : how || undefined,
      },
    ];
  }

  /**
   * Those that someone checks before printing again, in few words. What the file does not tell is left out.
   * Of a file with several plates, where one of them stops is said for that one.
   */
  function reminders(details: Details, plate?: Plate): { name: string; value: string }[] {
    const { slicing: its } = details;
    const more = (value: string, detail?: string) => (detail ? `${value} ${detail}` : value);
    const heats = its && [all(its.filaments.map(({ nozzle }) => nozzle), celsius), all(its.filaments.map(({ bed }) => bed), heat)];
    const width = its && brim(its).filter((part): part is string => !!part);
    return [
      ...essentials(details).map(({ name, value, more: detail }) => ({ name, value: more(value, detail) })),
      { name: t('slicing.brim'), value: width?.at(-1) ?? '-' },
      { name: t('reprint.heats'), value: heats?.every(Boolean) ? heats.join(' / ') : '-' },
      // What a printer does by itself needs nobody.
      ...stops(plate ? [plate] : details.plates)
        .filter(({ subject }) => subject !== 'stop_gcode')
        .map(({ name, parts }) => ({ name, value: parts.join(', ') })),
    ].filter(({ value }) => value !== '-');
  }

  function groups(details: Details): Group[] {
    const { layer_height: layer, slicing: its, plates } = details;
    if (!its) return [];
    const { infill, pattern, raft, bed, holes, outside, support_gap: gap } = its;
    const heats = all(its.filaments.map((one) => one.bed), heat);
    const held = supports(its, plates);
    const some = held.length && held[0] !== t('slicing.supports_none');
    return [
      {
        title: t('slicing.group_layers'),
        settings: [
          ...setting('layer_height', known(layer) && millimetres(layer)),
          ...varied(its),
          ...setting('first_layer', known(its.first_layer) && millimetres(its.first_layer)),
          ...setting('sequence', its.sequence && word('sequence', its.sequence)),
          ...setting('seam', its.seam && word('seam', its.seam), its.scarf && t('slicing.scarf')),
          ...painted(its, 'seam'),
          ...its.extras.flatMap((name) => setting(name, t('slicing.yes'))),
          ...painted(its, 'fuzzy_skin'),
          ...setting('sizes', !!holes && t('slicing.holes', { by: signed(holes) }), !!outside && t('slicing.outside', { by: signed(outside) })),
        ],
      },
      {
        title: t('slicing.group_strength'),
        settings: [
          ...setting('walls', known(its.walls) ? String(its.walls) : thick(its.wall_thickness), its.generator && word('generator', its.generator)),
          ...setting('infill', known(infill) && percent(infill), infill !== 0 && pattern && word('pattern', pattern)),
          ...setting('shells', ...shells(its)),
        ],
      },
      {
        title: t('slicing.group_hold'),
        settings: [
          ...setting('supports', ...held).map((one) => ({ ...one, more: unused(details) ? t('slicing.supports_unused') : undefined })),
          ...painted(its, 'supports', 'supports_ignored', 'supports_blocked'),
          ...(some
            ? setting(
                'support_gap',
                known(gap) && millimetres(gap),
                !!its.support_interface && t('slicing.interface_layers', its.support_interface),
              )
            : []),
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
      { title: t('slicing.group_stops'), settings: stops(plates) },
      { title: t('slicing.filament'), settings: filaments(its) },
    ].filter(({ settings }) => settings.length);
  }

  /** On one line each: the profile, then every setting but the filaments, which are one. */
  function lines(details: Details): Map<string, Setting> {
    const { partial, filaments: all = [] } = details.slicing ?? {};
    const loaded = all.map(({ profile, type }) => profile ?? type ?? (partial ? '' : t('slicing.filament_unknown')));
    const found = [
      ...setting('profile', details.slicing?.profile),
      ...groups(details).flatMap(({ settings }) => settings).filter(({ subject }) => subject !== 'filament'),
      ...setting('filament', together(loaded.filter(Boolean))),
    ];
    const told = new Map<string, Setting>();
    for (const one of found) {
      // Supports added by hand can be printed on one object, and not on another.
      const same = told.get(one.subject);
      told.set(one.subject, same ? { ...one, parts: [...same.parts, ...one.parts], mark: `${same.mark} ${one.mark}` } : one);
    }
    return told;
  }

  /** Of one filament, on one line: "245 C, bed 70 C". */
  const heats = ({ nozzle, bed }: Pick<Loaded, 'nozzle' | 'bed'>) =>
    known(nozzle) && known(bed) ? t('slicing.with_bed', { nozzle: celsius(nozzle), bed: heat(bed) }) : celsius(nozzle ?? 0);
  const surface = (value: string) => word('bed', value);

  /** What changed among them. What stays the same at the end of a line is not said again. */
  function changes(details: Details, previous: Details): Change[] {
    const partial = [details, previous].filter(({ slicing }) => slicing?.partial);
    const fair = (one: Details): Details => {
      const less = partial.length === 1 && partial[0]?.slicing;
      return less && one.slicing && !one.slicing.partial ? { ...one, slicing: asLittle(one.slicing, less) } : one;
    };
    const [now, before] = [lines(fair(details)), lines(fair(previous))];
    const both = (tells: (one: Details) => unknown) => !!tells(details) && !!tells(previous);
    const hands = both(({ slicing }) => slicing?.by_hand);
    const stopping = both(({ plates }) => plates.some(({ stops: told }) => told));
    /** What a file leaves out was not changed from its profile, or it cannot tell. */
    const told = (subject: string) => {
      if (now.has(subject) && before.has(subject)) return true;
      const owner = now.has(subject) ? details : previous;
      if (!owner.slicing?.partial) return false;
      return partial.length === 1 ? EXTRAS.has(subject) : owner.slicing.changed.includes(subject);
    };
    /** Whether both files can tell it: a G-code does not say what was painted. */
    const comparable = (subject: string) => {
      if (subject === 'varied' || subject.startsWith('hand_')) return hands;
      if (subject.startsWith('stop_')) return stopping;
      if (partial.length) return told(subject);
      return !PAIRED.has(subject) || (now.has(subject) && before.has(subject));
    };
    // Some are only told when they are on.
    const none = (subject: string) =>
      partial.length === 2 && !subject.startsWith('stop_') ? t('slicing.as_profile') : EXTRAS.has(subject) ? t('slicing.no') : '-';
    return [...new Set([...now.keys(), ...before.keys()])].filter(comparable).flatMap((subject) => {
      const [after, old] = [[...(now.get(subject)?.parts ?? [])], [...(before.get(subject)?.parts ?? [])]];
      if (after.join() === old.join()) {
        if (now.get(subject)?.mark === before.get(subject)?.mark) return [];
        after.push(t('slicing.otherwise'));
      }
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

  return { essentials, reminders, groups, changes, heats, surface, between };
}
