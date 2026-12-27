import type { Details, Loaded, Plate, Print, Project, Spool, WorkedSettings } from '@/api/client';

import { announced, type Row, traced } from './filament';
import { type Chosen, currentOf, madeFrom, plateOf, printsOf } from './files';

const isSliced = ({ file, version }: Chosen) =>
  file.role === 'sliced' || !!version.details?.plates.some(({ seconds, grams }) => seconds || grams);
const cameOut = (project: Project, one: Chosen) =>
  printsOf(project, one).some(({ result }) => result === 'success');

/**
 * What a printer gets to make a version again: itself once it is sliced, or else what was sliced from
 * it, those that came out well first. Without any, a version that was printed still says how it went.
 */
export function printable(project: Project, chosen: Chosen): Chosen | undefined {
  if (isSliced(chosen)) return chosen;
  const made = madeFrom(project, chosen).filter(isSliced);
  const good = made.filter((one) => cameOut(project, one));
  const among = good.length ? good : made;
  return (
    among.findLast(({ file, version }) => currentOf(file) === version) ??
    among.at(-1) ??
    (printsOf(project, chosen).length ? chosen : undefined)
  );
}

/** The print that tells the most: the last one that came out well, or the last one. */
export function lastTime(project: Project, chosen: Chosen, plate?: number): Print | undefined {
  const plates = chosen.version.details?.plates ?? [];
  const prints = printsOf(project, chosen).filter(
    (print) => !plate || plates.length < 2 || plateOf(plates, print)?.number === plate,
  );
  return prints.find(({ result }) => result === 'success') ?? prints[0];
}

/** The filament of a print, to look for it again. Nothing when a part of it came from no spool. */
export function usedBy({ spools, grams }: Print): Row[] {
  const known = spools.reduce((sum, one) => sum + one.grams, 0);
  // Weights are rounded when they are typed.
  if (!spools.length || known < (grams ?? 0) - 1) return [];
  return spools.map(({ id, name, source, material, color, look, grams: weight }) => ({
    material, color, look, grams: String(weight), spool: '', ...(id && { kept: { id, name, source } }),
  }));
}

/**
 * The filament that a plate takes. What was really used comes before what the file asks for, but a
 * print that failed only tells which filament it was, and not how much is needed.
 */
export function takes(plate?: Plate, last?: Print): Row[] {
  const well = last?.result === 'success';
  const used = last ? usedBy(last) : [];
  if (well && used.length) return used;
  const asked = announced(plate ? [plate] : []);
  if (asked.some(({ material, grams }) => material || grams)) return asked;
  if (used.length) return used.map((row) => ({ ...row, grams: '' }));
  return asked.map((row) => ({ ...row, grams: well ? String(last.grams ?? '') : '' }));
}

/** How a file prints a filament, when there is no doubt about which of its own it is. */
function loadedAs({ slicing }: Details, material: string | null): Loaded | undefined {
  const all = slicing?.filaments ?? [];
  const same = all.length > 1 ? all.filter(({ type }) => type?.toLowerCase() === material?.toLowerCase()) : all;
  return same.length === 1 ? same[0] : undefined;
}

/**
 * What a filament printed well with, on the same printer, when it never did at the temperatures of this
 * file. The first one was used most.
 */
export function otherwise(worked: readonly WorkedSettings[], details: Details, material: string | null): { best: WorkedSettings; own: Loaded } | undefined {
  const own = loadedAs(details, material);
  if (!own?.nozzle) return undefined;
  const here = worked.filter(({ printer }) => !printer || !details.printer || printer === details.printer);
  const [best] = here;
  const known = here.some(({ nozzle, bed }) => nozzle === own.nozzle && (bed === own.bed || bed === null || own.bed === null));
  return best && !known ? { best, own } : undefined;
}

/** One filament to print with, and the spool that has it. */
export interface Supply {
  row: Row;
  spool?: Spool | undefined;
  /** In grams, what this spool does not have. */
  missing: number;
  /** Another one like it, that has enough. */
  instead?: Spool;
}

/**
 * What several prints take in all, each of them a number of times. A spool may be enough for each one, and
 * not for all.
 */
export function needed(prints: readonly { rows: readonly Row[]; times: number }[], spools: readonly Spool[]): Supply[] {
  const all = new Map<string, Row & { sum: number }>();
  for (const { rows, times } of prints) {
    for (const { row, spool } of supplies(rows, spools)) {
      const key = nameOfSupply({ row, spool });
      const known = all.get(key) ?? { ...row, ...(spool && { spool: spool.id }), sum: 0 };
      known.sum += Number(row.grams) * times;
      all.set(key, known);
    }
  }
  const rows = [...all.values()].map(({ sum, ...row }) => ({ ...row, grams: sum ? String(Math.round(sum * 100) / 100) : '' }));
  return supplies(rows, spools);
}

/** What to call each filament that something tells apart, and how it looks: as its spool, or else as a print or the file says. */
export const recognised = (rows: readonly Row[], spools: readonly Spool[]) =>
  supplies(rows, spools)
    .filter(({ row }) => row.material || row.kept)
    .map(({ row, spool }) => ({
      ...paintOf({ row, spool }),
      name: spool?.name ?? row.kept?.name,
      material: row.material,
      grams: Number(row.grams),
    }));
export const paintOf = ({ row, spool }: Pick<Supply, 'row' | 'spool'>) => {
  const { color, look } = spool?.color ? spool : row;
  return { color, look };
};

/** What tells the filaments of several prints apart, or finds the same one again later. */
export const nameOfSupply = ({ row, spool }: Pick<Supply, 'row' | 'spool'>) =>
  spool?.id ?? [row.kept?.name, row.material, row.color].filter(Boolean).join(' ');

/**
 * The spool to put on the printer for each filament: the one of the last time, or one that looks the
 * same. Only shown: here, the likeliest one is better than none.
 */
export function supplies(rows: readonly Row[], spools: readonly Spool[]): Supply[] {
  return traced(rows, spools).map((row) => {
    const need = Number(row.grams);
    const fit = [row.kept?.id, row.spool, ...(row.likely ?? [])].flatMap((id) => spools.find((one) => one.id === id) ?? []);
    const enough = ({ left }: Spool) => left === null || left >= need;
    const own = fit.find(({ id }) => id === row.kept?.id || id === row.spool);
    const spool = own ?? fit.find(enough) ?? fit[0];
    const missing = spool && !enough(spool) ? need - (spool.left ?? 0) : 0;
    return { row, spool, missing, instead: missing ? fit.find(enough) : undefined };
  });
}
