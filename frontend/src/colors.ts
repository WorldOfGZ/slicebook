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
