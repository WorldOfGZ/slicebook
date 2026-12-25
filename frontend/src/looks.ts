import type { FilamentLook } from '@/api/client';
import { drawnColor } from '@/spools';

/** A filament, as its manager or a print describes it. */
export interface Painted {
  color: string | null;
  look?: FilamentLook | null | undefined;
}

/** Every colour to draw it with, one at least. */
export const colorsOf = ({ color, look }: Painted): string[] =>
  look?.colors.length ? look.colors.map(drawnColor) : [drawnColor(color)];

/** One colour after the other, without a line between them. */
const melted = (colors: string[]) => `linear-gradient(90deg, ${colors.join(', ')})`;
const striped = (colors: string[], size: number, unit: string) =>
  colors.map((color, at) => `${color} ${at * size}${unit} ${(at + 1) * size}${unit}`).join(', ');

/** What fills a round swatch. Its real colour, even black: nothing has to show in it. */
export function swatchOf({ color, look }: Painted): string {
  if (!look?.colors.length) return color || 'none';
  if (!look.side_by_side) return melted(look.colors);
  return `linear-gradient(90deg, ${striped(look.colors, 100 / look.colors.length, '%')})`;
}

/** What fills a bar, whatever its length. */
export function barOf(one: Painted): string {
  const colors = colorsOf(one);
  if (colors.length === 1) return colors[0] as string;
  return one.look?.side_by_side
    ? `repeating-linear-gradient(90deg, ${striped(colors, 6, 'px')})`
    : melted(colors);
}

const DRAWN = new Set(['silk', 'glossy', 'sparkle', 'marble']);
/** Whether its filament has to be drawn: one colour is not enough. Matte is how every spool looks. */
export const isDrawn = ({ look }: Painted): boolean =>
  !!look && (look.colors.length > 0 || look.finishes.some((one) => DRAWN.has(one)));
