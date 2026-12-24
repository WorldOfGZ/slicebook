import type { Piece, Plate, Point } from '@/api/client';

/** An object of a plate, with the number that the plan and the list give it. */
export interface Numbered extends Piece {
  number: number;
}

type Box = [left: number, bottom: number, right: number, top: number];

export function boxOf(points: readonly Point[]): Box {
  const [x, y] = [points.map((point) => point[0] ?? 0), points.map((point) => point[1] ?? 0)];
  return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)];
}

/** Whether a plan can show them all. */
export const drawable = (pieces: readonly Piece[]) => pieces.every(({ outline }) => outline.length > 2);

/** As people read: one row after the other, from the back of the bed. */
function inRows(pieces: readonly Piece[]): Piece[] {
  if (!drawable(pieces)) return [...pieces];
  const placed = pieces.map((piece) => {
    const [left, bottom, right, top] = boxOf(piece.outline);
    return { piece, x: (left + right) / 2, y: (bottom + top) / 2, tall: top - bottom };
  });
  placed.sort((a, b) => b.y - a.y);
  let [row, last] = [0, placed[0]?.y ?? 0];
  const rows = placed.map((one) => {
    if (last - one.y > one.tall / 2) [row, last] = [row + 1, one.y];
    return { ...one, row };
  });
  return rows.sort((a, b) => a.row - b.row || a.x - b.x).map(({ piece }) => piece);
}

/** Those of the same name together, in the order of the slicer. */
export function numbered(pieces: readonly Piece[]): Numbered[] {
  const names = [...new Set(pieces.map(({ name }) => name))];
  return names
    .flatMap((name) => inRows(pieces.filter((one) => one.name === name)))
    .map((piece, index) => ({ ...piece, number: index + 1 }));
}

/**
 * How much of a partial print gave nothing, in grams: what the objects that failed weigh, less what the
 * printer did not lay down. Nothing when nobody said what failed: all of it then counts as lost.
 */
export function lostOf(plate: Plate | undefined, failed: readonly string[], used: number): number | undefined {
  const chosen = plate?.pieces.filter(({ label }) => failed.includes(label)) ?? [];
  if (!plate || !chosen.length || chosen.some(({ grams }) => typeof grams !== 'number')) return undefined;
  // What goes around the objects is lost with the last of them.
  if (chosen.length === plate.pieces.length) return used;
  const whole = chosen.reduce((sum, { grams }) => sum + (grams ?? 0), 0);
  const spared = Math.max(0, (plate.grams ?? 0) - used);
  return Math.round(Math.min(used, Math.max(0, whole - spared)) * 100) / 100;
}
