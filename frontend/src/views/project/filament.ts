import type { FilamentLook, Plate, Print, Spool } from '@/api/client';
import { difference } from '@/colors';

/** What told which spool it is: what was in the printer, when it was last used, the colour of the file. */
export type Clue = 'printer' | 'use' | 'color';

/** Filament of a print, before it is saved: what is typed, and the spool it comes from. */
export interface Row {
  material: string | null;
  color: string | null;
  /** Of the spool that a print was written down with. */
  look?: FilamentLook | null;
  grams: string;
  /** The number of a spool, or nothing. */
  spool: string;
  /** Of what was in the printer. */
  brand?: string | null;
  /** Whether this was in the printer. Otherwise, it is what the file asks for. */
  loaded?: boolean;
  /** Until someone chooses. */
  clue?: Clue | undefined;
  /** The spool that a print was written down with. Its manager may not have it any more. */
  kept?: { id: string; name: string; source: string | null };
  /** The spools that it may come from, the likeliest first. */
  likely?: string[];
}

/** When a printer says that a print ended, and how many seconds it took. */
export interface Ended {
  at: Date;
  seconds: number;
}

export const blank = (grams = ''): Row => ({ material: null, color: null, grams, spool: '' });

/** What the plates announce, one line for each filament. */
export function announced(plates: readonly Plate[]): Row[] {
  const rows = new Map<string, Row & { total: number }>();
  for (const { filaments, grams } of plates) {
    const known = filaments.length ? filaments : [{ type: null, color: null, grams }];
    for (const { type, color, grams: weight } of known) {
      const key = `${type} ${color}`;
      const row = rows.get(key) ?? { ...blank(), material: type ?? null, color: color ?? null, total: 0 };
      row.total += weight ?? 0;
      rows.set(key, row);
    }
  }
  const found = [...rows.values()].map(({ total, ...row }) => ({
    ...row,
    grams: total ? String(Math.round(total * 100) / 100) : '',
  }));
  return found.length ? found : [blank()];
}

/** What was written, with what no spool gave. */
export function written({ spools, grams }: Print): Row[] {
  const rows = spools
    .filter(({ id }) => id)
    .map(({ id, name, source, material, color, look, grams: weight }): Row => ({
      material, color, look, grams: String(weight), spool: id, kept: { id, name, source },
    }));
  const rest = Math.round(((grams ?? 0) - spools.reduce((sum, one) => sum + one.grams, 0)) * 100) / 100;
  return rest > 0 || !rows.length ? [...rows, blank(rest > 0 ? String(rest) : '')] : rows;
}

export const total = (rows: readonly Row[]) =>
  Math.round(rows.reduce((sum, { grams }) => sum + (Number(grams) || 0), 0) * 100) / 100;

/** How different two colours may look and still have the same name. The server has the same (materials.py). */
const NEAR = 15;
/** Those that look nearly as close as the closest one: nothing tells which of them it is. */
const AS_CLOSE = 8;
/** Under this, it is the same colour, written by the same hand. */
const SAME = 1;
/** Managers of spools hear of a print up to this long after it ended, in milliseconds. */
const LATE = 30 * 60_000;

/** Whether a spool was used by a print: what is left of it then already counts that print. */
export function servedFor({ used_at }: Spool, job?: Ended): boolean {
  if (!used_at || !job) return false;
  const after = new Date(used_at).getTime() - job.at.getTime();
  return after >= -job.seconds * 1000 && after <= LATE;
}

const plain = (text: string) => text.trim().replace(/\s+/g, ' ').toLowerCase();
const twins = (spools: readonly Spool[]) => new Set(spools.map(({ name, color }) => `${name} ${color}`)).size === 1;

/** Those of the closest colour, or nearly. None when even that one is far. */
function closest(spools: readonly Spool[], color: string | null): Spool[] {
  const far = new Map(spools.map((one) => [one, one.color && color ? difference(one.color, color) : Infinity]));
  const least = Math.min(...far.values());
  if (least > NEAR) return [];
  const most = least < SAME ? SAME : least + AS_CLOSE;
  const distance = (one: Spool) => far.get(one) ?? Infinity;
  return spools.filter((one) => distance(one) <= most).sort((a, b) => distance(a) - distance(b));
}

/** What fits one filament. */
interface Fit {
  row: Row;
  /** All those of its material. */
  spools: Spool[];
  /** Those of its colour, and of its brand when it is known. */
  sure: Spool[];
  /** The same, whatever their brand. */
  near: Spool[];
}

function fit(row: Row, all: readonly Spool[]): Fit {
  const { material, color, brand } = row;
  const spools = all.filter((one) => material && one.material && plain(one.material) === plain(material));
  const ofBrand = spools.filter((one) => !brand || !one.brand || plain(one.brand) === plain(brand));
  const sure = closest(ofBrand, color);
  return { row, spools, sure, near: sure.length ? sure : closest(spools, color) };
}

/**
 * Finds the spools that the filaments of a print come from, only when there is no doubt: a wrong one is
 * worse than none. What was in the printer comes first, then which of those that fit was used around the
 * print, and the colour of the file last: people often leave the ones of their slicer (docs/adr/0031).
 */
export function traced(rows: readonly Row[], spools: readonly Spool[], job?: Ended): Row[] {
  const fits = rows.map((row) => fit(row, spools));
  // Used by this print, and like nothing that it should have used: a colour of its file must be wrong.
  const strange = spools.filter((one) => servedFor(one, job) && !fits.some(({ near }) => near.includes(one)));
  return fits.map(({ row, spools: own, sure, near }) => {
    if (row.spool) return row;
    const odd = row.loaded ? [] : strange.filter((one) => own.includes(one));
    const served = near.filter((one) => servedFor(one, job));
    const likely = [...new Set([...served, ...(served.length ? [] : odd), ...near])].map(({ id }) => id);
    const from = (one: Spool | undefined, clue: Clue): Row =>
      one ? { ...row, spool: one.id, clue: row.loaded ? 'printer' : clue, likely } : { ...row, likely };
    if (sure.length && served.length === 1) return from(served[0], sure.length > 1 ? 'use' : 'color');
    if (served.length || odd.length) return from(undefined, 'use');
    // Of spools that are all the same, the others are still in their box.
    const opened = twins(sure) ? sure.filter(({ used_at }) => used_at) : [];
    return from(sure.length === 1 ? sure[0] : opened.length === 1 ? opened[0] : undefined, 'color');
  });
}
