import type { Plate, Print, Project, Spool } from '@/api/client';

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

/** One filament to print with, and the spool that has it. */
export interface Supply {
  row: Row;
  spool?: Spool;
  /** In grams, what this spool does not have. */
  missing: number;
  /** Another one like it, that has enough. */
  instead?: Spool;
}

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
