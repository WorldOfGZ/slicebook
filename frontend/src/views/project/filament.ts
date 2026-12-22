import type { Plate, Print, Spool } from '@/api/client';

/** Filament of a print, before it is saved: what is typed, and the spool it comes from. */
export interface Row {
  material: string | null;
  color: string | null;
  grams: string;
  /** The number of a spool, or nothing. */
  spool: string;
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
    .map((one) => ({ material: one.material, color: one.color, grams: String(one.grams), spool: one.id }));
  const rest = Math.round(((grams ?? 0) - spools.reduce((sum, one) => sum + one.grams, 0)) * 100) / 100;
  return rest > 0 || !rows.length ? [...rows, blank(rest > 0 ? String(rest) : '')] : rows;
}

export const total = (rows: readonly Row[]) =>
  Math.round(rows.reduce((sum, { grams }) => sum + (Number(grams) || 0), 0) * 100) / 100;

/** How far two colours may be and still have the same name, from 0 to 441. */
const NEAR = 60;

function distance(a: string, b: string): number {
  const parts = (color: string) => [1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16));
  const [one, other] = [parts(a), parts(b)];
  return Math.hypot(...one.map((value, i) => value - (other[i] ?? 0)));
}

/** The spool that a filament must come from. Only when there is no doubt: people choose otherwise. */
export function obvious({ material, color }: Row, spools: readonly Spool[]): string {
  if (!material || !color) return '';
  const fitting = spools.filter(
    (one) =>
      one.material?.toLowerCase() === material.toLowerCase() &&
      one.color &&
      distance(one.color, color) <= NEAR,
  );
  return fitting.length === 1 ? (fitting[0]?.id ?? '') : '';
}
