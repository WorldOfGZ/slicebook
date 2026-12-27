import { computed, type MaybeRefOrGetter, toValue } from 'vue';
import { useI18n } from 'vue-i18n';

import type { ArticleShape, FilamentLook, ObjectPicture, Project, Sheet, SheetPrint, Spool } from '@/api/client';
import { nameOf } from '@/colors';
import { useMeasures } from '@/i18n/format';

import { lastTime, nameOfSupply, needed, paintOf, recognised, takes } from './again';
import { type Row, total } from './filament';
import { find, madeOf, pictureOf } from './files';

/** As many objects as a sheet may be for. */
export const MOST = 99;
/** More boxes than this are one number: nobody would look for the 57th. */
export const BOXES = 24;

/** A plate to print, some times. */
export interface PrintLine extends SheetPrint {
  key: string;
  name: string;
  /** Its own, or the one of what it was made from. */
  picture: ObjectPicture | undefined;
  /** What one print takes, or nothing while nobody knows. */
  takes: string;
  filaments: { color: string | null; look?: FilamentLook | null | undefined; name: string }[];
  notes: string[];
  seconds: number;
  grams: number;
  rows: Row[];
}

/** Something to buy: an article, or a filament that the spools lack. */
export interface BuyLine {
  key: string;
  /** How many, or how much: "8 x". */
  count: string;
  name: string;
  ticked: boolean;
  /** The reference that a shop finds it by. */
  about: string;
  link: string;
  /** What one has of it already, when that is not enough. */
  short: string;
  price: string | undefined;
  /** What it is, and all that it takes, which is what a tick says to have. */
  article?: { id: string; shape: ArticleShape; needed: number };
  filament?: { key: string; color: string | null; look?: FilamentLook | null | undefined; grams: number };
}

/** A box of a print once someone touched it, until the server answers. */
export const touched = (sheet: Sheet, line: SheetPrint, box: number, on: boolean): Sheet => ({
  ...sheet,
  prints: sheet.prints.map((one) =>
    one.file_id === line.file_id && one.plate === line.plate
      ? { ...one, ticked: on ? [...one.ticked, box].sort((a, b) => a - b) : one.ticked.filter((other) => other !== box) }
      : one,
  ),
});

/** The first box that is free, for those that are a number. */
export const freeBox = ({ needed: all, ticked }: SheetPrint): number | undefined =>
  Array.from({ length: all }, (_, at) => at + 1).find((box) => !ticked.includes(box));

/** The sheet of a project as it is read, on the screen and on paper. */
export function useSheet(
  project: MaybeRefOrGetter<Project | undefined>,
  sheet: MaybeRefOrGetter<Sheet | undefined>,
  /** Those at hand, when their manager told. */
  spools: MaybeRefOrGetter<Spool[] | undefined>,
) {
  const { t, locale } = useI18n();
  const { duration, grams, weight, money } = useMeasures();
  /** Nothing while nobody said in which currency. */
  const price = (value: number): string | undefined => {
    const currency = toValue(project)?.complete.currency;
    return currency ? money(value, currency) : undefined;
  };

  /** "PETG, yellow", when nothing gives it a name. */
  function called(material: string | null, color: string | null): string {
    if (!material || !color) return material ?? '';
    return t('sheet.filament', { material, color: t(`color.${nameOf(color)}`).toLocaleLowerCase(locale.value) });
  }

  const prints = computed(() => {
    const all = toValue(project);
    return (toValue(sheet)?.prints ?? []).flatMap((one): PrintLine[] => {
      const chosen = all && find(all, one.file_id, one.number);
      // The project is older than its sheet: the next answer has both.
      if (!chosen) return [];
      const { file, version } = chosen;
      const plates = version.details?.plates ?? [];
      const plate = plates.find(({ number }) => number === one.plate) ?? (plates.length === 1 ? plates[0] : undefined);
      const last = lastTime(all, chosen, one.plate ?? undefined);
      const rows = takes(plate, last);
      const seconds = (last?.result === 'success' ? last.seconds : null) ?? plate?.seconds ?? 0;
      const heavy = total(rows);
      const what = [seconds && duration(seconds), heavy && grams(heavy)].filter(Boolean).join(', ');
      const which = one.plate && (plate?.name ? t('files.plate_named', { number: one.plate, name: plate.name }) : t('files.plate', { number: one.plate }));
      return [{
        ...one,
        key: `${one.file_id}/${one.plate ?? ''}`,
        name: [t('files.name_version', { name: file.name, number: one.number }), which].filter(Boolean).join(', '),
        picture: [chosen, ...madeOf(all, chosen)].map((from, at) => pictureOf(from, at ? undefined : (one.plate ?? undefined))).find(Boolean),
        takes: what && one.needed > 1 ? t('sheet.each', { what }) : what,
        filaments: recognised(rows, toValue(spools) ?? []).map(({ name, material, grams: each, ...paint }) => ({
          ...paint,
          name: [name ?? called(material, paint.color), rows.length > 1 && each && grams(each)].filter(Boolean).join(', '),
        })),
        notes: [
          file.role !== 'sliced' && !what && t('sheet.unsliced'),
          file.yields > 1 && t('complete.makes', { n: file.yields }),
          one.noted && t('sheet.noted', one.noted),
        ].filter((note) => !!note) as string[],
        seconds,
        grams: heavy,
        rows,
      }];
    });
  });

  const articles = computed(() =>
    (toValue(sheet)?.articles ?? []).flatMap(({ hardware_id, shape, needed: all, have }) => {
      const one = toValue(project)?.hardware.find(({ id }) => id === hardware_id);
      if (!one) return [];
      const missing = Math.max(0, all - have);
      return [{ one, shape, all, have, missing }];
    }),
  );
  /** Only for what is still to be printed, and only when the spools are known. */
  const lacking = computed(() => {
    const known = toValue(spools);
    if (!known) return [];
    const left = prints.value.map(({ rows, needed: all, ticked }) => ({ rows, times: all - ticked.length }));
    return needed(left.filter(({ times }) => times), known)
      .filter(({ row, spool, missing, instead }) => (spool ? missing && !instead : row.material || row.kept))
      .map((supply) => ({ supply, key: nameOfSupply(supply), grams: supply.missing || Number(supply.row.grams) || 1 }));
  });

  const buys = computed((): BuyLine[] => [
    ...articles.value.map(({ one, shape, all, have, missing }) => ({
      key: one.id,
      count: t('complete.times', { n: all }),
      name: one.name,
      ticked: !missing,
      about: one.reference,
      link: one.link,
      short: have && missing ? t('sheet.short', { have, missing }) : '',
      price: one.price === null ? undefined : price(one.price * (missing || all)),
      article: { id: one.id, shape, needed: all },
    })),
    ...lacking.value.map(({ supply: { row, spool }, key, grams: missing }) => {
      const wanted = Number(row.grams) && grams(Number(row.grams));
      const left = spool?.left ?? null;
      return {
        key,
        count: grams(missing),
        name: spool?.name ?? row.kept?.name ?? called(row.material, row.color),
        ticked: (toValue(sheet)?.filaments.find(({ filament }) => filament === key)?.grams ?? 0) >= missing,
        about: '',
        link: '',
        short:
          left !== null ? t('sheet.spool_short', { needed: wanted, left: grams(Math.max(0, left)) })
          : wanted ? t('sheet.no_spool', { needed: wanted })
          : t('reprint.no_spool'),
        price: undefined,
        filament: { key, ...paintOf({ row, spool }), grams: missing },
      };
    }),
  ]);

  const count = <T,>(of: readonly T[], value: (one: T) => number) => of.reduce((sum, one) => sum + value(one), 0);
  /** How many boxes there are, and how many are ticked. */
  const printed = computed(() => ({
    done: count(prints.value, ({ ticked }) => ticked.length),
    all: count(prints.value, ({ needed: all }) => all),
  }));
  const bought = computed(() => ({ done: buys.value.filter(({ ticked }) => ticked).length, all: buys.value.length }));

  const left = (what: string, { done }: { done: number }) => (what && done ? t('sheet.left', { what }) : what);
  const toPrint = computed(() => {
    const { done, all } = printed.value;
    if (all && done === all) return t('sheet.printed');
    const sum = (of: 'seconds' | 'grams') => count(prints.value, (one) => one[of] * (one.needed - one.ticked.length));
    const what = [t('prints.count', all - done), sum('seconds') && duration(sum('seconds')), sum('grams') && weight(sum('grams'))];
    return all ? left(what.filter(Boolean).join(', '), printed.value) : '';
  });
  const toBuy = computed(() => {
    const { done, all } = bought.value;
    if (all && done === all) return t('sheet.bought');
    const missing = articles.value.filter((one) => one.missing);
    const amount = price(count(missing, ({ one, missing: n }) => (one.price ?? 0) * n));
    const unpriced = amount ? missing.filter(({ one }) => one.price === null).length : 0;
    const what = [unpriced < missing.length && amount, unpriced && t('sheet.unpriced', unpriced)];
    return left(what.filter(Boolean).join(', '), bought.value);
  });

  return { prints, buys, printed, bought, toPrint, toBuy };
}
