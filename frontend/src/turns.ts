import frame from '@/assets/spools/frame.json';
import { colorsOf, type Painted } from '@/looks';

/*
 * The filament of a spool, drawn over the pictures that were made beforehand. In millimetres, from the
 * middle of the side that faces us: frame.json says where that is (scripts/draw-spools.mjs). There is no
 * perspective, so every turn is the same ellipse, only moved through the width.
 */

type Pair = [number, number];
const pair = ([x = 0, y = 0]: number[]): Pair => [x, y];
const { hub, full, width } = frame;
const [right, up, through] = [frame.right, frame.up, frame.through].map(pair) as [Pair, Pair, Pair];

/** From there to the pictures. */
export const PLACE = `matrix(${[...right, ...up, ...frame.centre].join(' ')})`;

/** The way through the width, seen from the front: what is behind shows on that side. */
const BEHIND = ((): Pair => {
  const area = right[0] * up[1] - right[1] * up[0];
  return [
    (through[0] * up[1] - through[1] * up[0]) / area,
    (right[0] * through[1] - right[1] * through[0]) / area,
  ];
})();
const BEHIND_ANGLE = Math.atan2(BEHIND[1], BEHIND[0]);

/** Something to draw: attributes of a path. */
export interface Mark {
  d: string;
  fill?: string;
  stroke?: string;
  'stroke-width'?: number;
  opacity?: number;
}

const short = (value: number) => Math.round(value * 100) / 100;
const at = (radius: number, angle: number, deep = 0): Pair => [
  short(radius * Math.cos(angle) + deep * BEHIND[0]),
  short(radius * Math.sin(angle) + deep * BEHIND[1]),
];

function disc(radius: number, deep: number, fill: string): Mark {
  const [x, y] = at(0, 0, deep);
  const r = short(radius);
  return { d: `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`, fill };
}

const channels = (color: string) => [1, 3, 5].map((from) => parseInt(color.slice(from, from + 2), 16));

/** From one colour to the next, and back to the first one, with a rest on each. */
function meltedAt(colors: string[], turn: number): string {
  const place = turn * colors.length;
  const [now, then] = [0, 1].map((more) => channels(colors[(Math.floor(place) + more) % colors.length] as string));
  const share = Math.max(0, (place % 1) - 0.3) / 0.7;
  const mixed = share * share * (3 - 2 * share);
  return `rgb(${(now as number[]).map((one, i) => Math.round(one + ((then as number[])[i] as number - one) * mixed)).join(' ')})`;
}

/** How finely a colour melts into the next one, on the outside and on the side that faces us. */
const STEPS = { outside: 24, side: 36 };
/** Turns are drawn larger than they are, or two colours side by side would be a third one. */
const TURNS = { outside: 5, side: 4 };

/** The bands of colour of a spool, from the farthest to the nearest. */
function outside(colors: string[], sideBySide: boolean, radius: number): Mark[] {
  const count = sideBySide ? TURNS.outside * colors.length : STEPS.outside;
  return Array.from({ length: count }, (_, i) => {
    const color = sideBySide ? (colors[i % colors.length] as string) : meltedAt(colors, 0.08 + ((i + 0.5) / count) * 0.95);
    return disc(radius, width * (1 - i / count), color);
  });
}

/** The same on the side, from the last turn to the first one. */
function side(colors: string[], sideBySide: boolean, radius: number): Mark[] {
  const share = (radius - hub) / (full - hub);
  const count = sideBySide ? Math.max(2, Math.round(TURNS.side * share)) * colors.length : STEPS.side;
  return Array.from({ length: count }, (_, i) => {
    const color = sideBySide ? (colors[i % colors.length] as string) : meltedAt(colors, 0.12 + ((i + 0.5) / count) * 1.35);
    return disc(radius - (i / count) * (radius - hub), 0, color);
  });
}

const LAYERS = 16;
/** Silk shines where its turns run across the light, like the grooves of a record. */
function sheen(radius: number, strength: number): { outside: Mark[]; side: Mark[] } {
  const most = 1 - (1 - strength) ** (1 / LAYERS);
  /** How far from the middle it still shines that much. */
  const reach = (share: number, fine: number) =>
    Math.asin(Math.min(1, Math.sqrt(1 - share ** (2 / fine)) / frame.tilt));
  const layers = Array.from({ length: LAYERS }, (_, i) => (i + 0.5) / LAYERS);
  const seen = Math.cos(frame.shine - BEHIND_ANGLE) > 0 ? frame.shine : frame.shine + Math.PI;
  const arc = (to: Pair, forward: 0 | 1) => `A${short(radius)} ${short(radius)} 0 0 ${forward} ${to.join(' ')}`;
  return {
    outside: layers.map((share) => {
      const wide = reach(share, 24);
      const [from, to] = [seen - wide, seen + wide];
      const d = `M${at(radius, from).join(' ')}${arc(at(radius, to), 1)}L${at(radius, to, width).join(' ')}${arc(at(radius, from, width), 0)}Z`;
      return { d, fill: '#fff', opacity: short(most) };
    }),
    side: layers.map((share) => {
      const wide = reach(share, 60);
      const d = [frame.shine, frame.shine + Math.PI]
        .map((middle) => `M0 0L${at(radius, middle - wide).join(' ')}${arc(at(radius, middle + wide), 1)}Z`)
        .join('');
      return { d, fill: '#fff', opacity: short(most) };
    }),
  };
}

/** Always the same ones, so that a spool does not change each time that it is shown. */
function dice(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 2 ** 32;
  };
}

interface Grain {
  /** How many on a square decimetre. */
  many: number;
  sizes: { width: number; opacity: number }[];
  color: string;
  /** How far it runs, in steps. A fleck stays where it is. */
  steps: number;
}
const FLECKS: Grain = {
  many: 210, color: '#fff', steps: 0,
  sizes: [{ width: 1.1, opacity: 0.9 }, { width: 1.6, opacity: 0.6 }, { width: 2.3, opacity: 0.8 }],
};
const STONE: Grain = {
  many: 130, color: '#2b2b2e', steps: 3,
  sizes: [{ width: 1.6, opacity: 0.6 }, { width: 2.8, opacity: 0.55 }, { width: 4.2, opacity: 0.5 }],
};

/** What is in the plastic, on the outside and on the side that faces us. */
function grains({ many, sizes, color, steps }: Grain, radius: number): { outside: Mark[]; side: Mark[] } {
  const next = dice(7);
  const drawn = (area: number, place: () => Pair): Mark[] =>
    sizes.map(({ width: size, opacity }) => {
      const count = Math.round((many * area) / 1e4 / sizes.length);
      const d = Array.from({ length: count }, () => {
        const run = Array.from({ length: steps }, () => `l${short((next() - 0.5) * 9)} ${short((next() - 0.5) * 9)}`);
        return `M${place().join(' ')}${run.join('') || 'h0'}`;
      }).join('');
      return { d, fill: 'none', stroke: color, 'stroke-width': size, opacity };
    });
  return {
    outside: drawn(Math.PI * radius * width, () => at(radius, BEHIND_ANGLE + (next() - 0.5) * Math.PI, next() * width)),
    side: drawn(Math.PI * (radius ** 2 - hub ** 2), () =>
      at(Math.sqrt(hub ** 2 + next() * (radius ** 2 - hub ** 2)), next() * 2 * Math.PI)),
  };
}

/** Everything to draw on the filament of a spool, for how full it looks, from 0 to 1. */
export function marksOf(one: Painted, share: number): Mark[] {
  const colors = colorsOf(one);
  const finishes = one.look?.finishes ?? [];
  // The section grows with the weight, not the radius.
  const radius = Math.sqrt(hub ** 2 + share * (full ** 2 - hub ** 2));
  const more = [
    finishes.includes('sparkle') && grains(FLECKS, radius),
    finishes.includes('marble') && grains(STONE, radius),
    finishes.includes('silk') && sheen(radius, 0.42),
    finishes.includes('glossy') && sheen(radius, 0.26),
  ].filter((found) => found !== false);
  const several = colors.length > 1;
  const sideBySide = !!one.look?.side_by_side;
  return [
    ...(several ? outside(colors, sideBySide, radius) : []),
    ...more.flatMap((found) => found.outside),
    ...(several ? side(colors, sideBySide, radius) : [disc(radius, 0, colors[0] as string)]),
    ...more.flatMap((found) => found.side),
  ];
}
