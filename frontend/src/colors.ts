/** From the light of a screen to the one that the eye measures, white being 1 everywhere. */
const LIGHT = [
  [0.4124564 / 0.95047, 0.3575761 / 0.95047, 0.1804375 / 0.95047],
  [0.2126729, 0.7151522, 0.072175],
  [0.0193339 / 1.08883, 0.119192 / 1.08883, 0.9503041 / 1.08883],
];
const linear = (value: number) => (value > 0.04045 ? ((value + 0.055) / 1.055) ** 2.4 : value / 12.92);
const felt = (light: number) => (light > 216 / 24389 ? Math.cbrt(light) : ((24389 / 27) * light + 16) / 116);

/** How light a colour is, then from green to red, and from blue to yellow (CIELAB). */
function seen(color: string): [number, number, number] {
  const screen = [1, 3, 5].map((at) => linear(parseInt(color.slice(at, at + 2), 16) / 255));
  const [x = 0, y = 0, z = 0] = LIGHT.map((row) =>
    felt(row.reduce((sum, part, i) => sum + part * (screen[i] ?? 0), 0)),
  );
  return [116 * y - 16, 500 * (x - y), 200 * (y - z)];
}

/** What people call a colour, with several of each: a pale blue and a navy are both blue. */
const NAMES = {
  white: ['#ffffff', '#e8e6e0'],
  grey: ['#8b9296', '#c0c0c0', '#55585a', '#5f6878'],
  black: ['#1d1f21', '#000000'],
  beige: ['#e6d3b1', '#d2b48c', '#f3e4d8'],
  yellow: ['#f0b010', '#ffe600', '#f7e27a'],
  orange: ['#e8641b', '#ff8c1a', '#ffa64d'],
  red: ['#b3202c', '#ff1a1a', '#7a1420'],
  pink: ['#f4a6c0', '#e84a8a', '#ffc9d6'],
  purple: ['#7b3fa0', '#b48ad0', '#43245c', '#6040b8', '#8f0f52'],
  blue: ['#2f6f8f', '#1f4fd0', '#7fb8e6', '#14284f', '#0c2a90', '#a6d5e2', '#1a1aff'],
  turquoise: ['#1fb5ad', '#7fdcd3'],
  green: ['#4f8a3a', '#22b14c', '#a8d672', '#1f4d2b'],
  brown: ['#7a4a2b', '#4b2e1e', '#a0693c', '#96472e'],
} as const;
export type ColorName = keyof typeof NAMES;

/** The word for a colour, as #rrggbb. */
export function nameOf(color: string): ColorName {
  const all = Object.entries(NAMES).flatMap(([name, ways]) => ways.map((way) => ({ name: name as ColorName, far: difference(way, color) })));
  return all.reduce((best, one) => (one.far < best.far ? one : best)).name;
}

/**
 * How different two colours look, as #rrggbb. Under 1, nobody tells them apart. White and black are
 * 100. The server works it out in the same way (services/colors.py).
 */
export function difference(one: string, other: string): number {
  const [[light, red, yellow], [lightToo, redToo, yellowToo]] = [seen(one), seen(other)];
  const [vivid, vividToo] = [Math.hypot(red, yellow), Math.hypot(redToo, yellowToo)];
  const both = Math.sqrt(vivid * vividToo);
  const less = vivid - vividToo;
  // What is left of the distance once they are as vivid: another hue.
  const hue = Math.max(0, (red - redToo) ** 2 + (yellow - yellowToo) ** 2 - less ** 2);
  return Math.hypot(light - lightToo, less / (1 + 0.045 * both), Math.sqrt(hue) / (1 + 0.015 * both));
}
