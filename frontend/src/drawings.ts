import type { ArticleShape } from '@/api/client';
import { plain } from '@/plain';

/**
 * What an article looks like, drawn from its name: "M3 x 12" says how long a screw is. One unit is one
 * millimetre in a view of 32 by 16, so that a drawer of small screws shows small screws.
 */

/** In the order in which they are painted. */
export const LAYERS = ['back', 'dark', 'mid', 'light', 'ring', 'hole', 'marks', 'wire'] as const;
export type Drawing = Partial<Record<(typeof LAYERS)[number], string>>;

/** All of them, each with a size that shows it well. */
export const SAMPLES: Record<ArticleShape, string> = {
  screw: 'M4 x 18',
  nut: 'M6',
  washer: 'M6',
  insert: 'M5',
  disc: '12 x 4',
  bearing: '',
  spring: '8 x 22',
  rod: '5 x 26',
  cable: '',
  board: '',
  bottle: '',
  box: '',
};
export const SHAPES = Object.keys(SAMPLES) as ArticleShape[];

/** A path whose numbers are not longer than what an eye can see. */
const path = (parts: TemplateStringsArray, ...values: number[]): string =>
  parts.reduce((text, part, at) => `${text}${Math.round((values[at - 1] ?? 0) * 100) / 100}${part}`);
const box = (x: number, y: number, w: number, h: number) => path`M${x} ${y}h${w}v${h}h${-w}z`;
/** A circle that lies on the table. */
const FLAT = 0.4;
const disc = (cx: number, cy: number, r: number) =>
  path`M${cx - r} ${cy}a${r} ${r * FLAT} 0 1 0 ${2 * r} 0a${r} ${r * FLAT} 0 1 0 ${-2 * r} 0z`;
/** Something round, seen from above: its side and its top. */
function drum(across: number, high: number) {
  const r = across / 2;
  const y = 15.8 - r * FLAT - high;
  return { r, y, dark: path`M0 ${y}v${high}a${r} ${r * FLAT} 0 0 0 ${across} 0v${-high}z`, light: disc(r, y, r) };
}
const repeat = (times: number, one: (at: number) => string) => Array.from({ length: Math.max(0, times) }, (_, at) => one(at)).join('');
const most = Math.min;

interface Sizes {
  /** Of the thread, after its M. */
  metric: number;
  /** "12 x 4", with the thread first if there is one. */
  first: number;
  second: number;
}
const NUMBER = String.raw`(\d+(?:[.,]\d+)?)`;
const METRIC = new RegExp(String.raw`\bm${NUMBER}`);
const PAIR = new RegExp(String.raw`${NUMBER}(?: ?mm)? ?x ?${NUMBER}`);
const read = (text?: string) => Number(text?.replace(',', '.') ?? 0);

function sizesOf(name: string): Sizes {
  const text = plain(name).replaceAll('\u00d7', 'x');
  const pair = PAIR.exec(text);
  return { metric: read(METRIC.exec(text)?.[1]), first: read(pair?.[1]), second: read(pair?.[2]) };
}

const DRAW: Record<ArticleShape, (sizes: Sizes) => Drawing> = {
  screw({ metric, first, second }) {
    const d = most(metric || first || 4, 8);
    const long = most(second || 12, 32 - d);
    const r = d * 0.8;
    const y = 15 - r;
    return {
      mid: box(0, y - r, d, 2 * r) + box(d, y - d / 2, long, d),
      light: box(0, y - r, d, 0.6 * r) + box(d, y - d / 2, long, d * 0.3),
      marks: repeat(Math.floor(long) - 1, (at) => path`M${d + 1 + at} ${y - d / 2}l-0.5 ${d}`),
    };
  },
  nut({ metric, first }) {
    const d = most(metric || first || 5, 12);
    const across = (1.6 * d + 0.7) * 1.155;
    const high = 0.8 * d;
    const [q, deep] = [across / 4, across * 0.433 * FLAT];
    const y = 15.8 - deep - high;
    return {
      dark: path`M0 ${y}l${q} ${deep}v${high}l${-q} ${-deep}zM${across} ${y}l${-q} ${deep}v${high}l${q} ${-deep}z`,
      mid: box(q, y + deep, 2 * q, high),
      light: path`M0 ${y}l${q} ${-deep}h${2 * q}l${q} ${deep}l${-q} ${deep}h${-2 * q}z`,
      hole: disc(across / 2, y, d / 2),
    };
  },
  washer({ metric, first }) {
    const d = most(metric || first || 5, 14);
    const { r, y, dark, light } = drum(2.1 * d + 0.5, 0.15 * d + 0.3);
    return { dark, light, hole: disc(r, y, d * 0.53) };
  },
  insert({ metric, first, second }) {
    // "M3 x 5.7" gives its thread and its length, "6.3 x 7" its own size.
    const thread = most(metric || 3, 8);
    const wide = most(first && first !== metric ? first : thread * 2, 16);
    const high = most(second || thread * 1.55, 14);
    const top = 15 - high;
    return {
      mid: box(0, top, wide, high),
      light: box(0, top, wide, high * 0.25),
      ring: box(0, top + high * 0.42, wide, high * 0.16),
      marks: repeat(Math.floor(wide / 0.8) - 1, (at) => path`M${1.2 + at * 0.8} ${top}l-0.9 ${high}`),
    };
  },
  disc({ first, second }) {
    const { dark, light } = drum(most(first || 8, 26), most(second || 3, 5));
    return { dark, light };
  },
  bearing() {
    const { r, y, dark, light } = drum(22, 7);
    return { dark, light, ring: disc(r, y, 7.6), hole: disc(r, y, 4) };
  },
  spring({ first, second }) {
    const wide = most(first || 7, 13);
    const long = most(second || 18, 30);
    const turns = Math.max(3, Math.round(long / 2.8));
    const step = (long - 1) / turns;
    const half = (from: number, to: number, start: number) =>
      repeat(turns, (at) => path`M${0.6 + (at + start) * step} ${from}L${0.6 + (at + start + 0.5) * step} ${to}`);
    return { back: half(14.5, 14.5 - wide, 0.5), wire: half(14.5 - wide, 14.5, 0) };
  },
  rod({ metric, first, second }) {
    const d = most(metric || first || 5, 13);
    const long = most(second || 26, 29);
    const y = 15 - d;
    const [rx, ry] = [d * 0.2, d / 2];
    return {
      mid: path`M${rx} ${y}H${long}v${d}H${rx}a${rx} ${ry} 0 0 1 0 ${-d}z`,
      light: box(rx, y + d * 0.12, long - rx, d * 0.22),
      ring: path`M${long} ${y}a${rx} ${ry} 0 1 0 0 ${d}a${rx} ${ry} 0 1 0 0 ${-d}z`,
    };
  },
  cable: () => ({
    back: disc(11, 11.5, 9.5) + disc(11, 9.3, 9.5),
    wire: `${disc(11, 10.4, 9.5)}${disc(11, 8.2, 9.5)}M20.5 10.4c3 .5 4 4 9 3.6`,
  }),
  board() {
    const on = (x: number, y: number, w: number, h: number) =>
      path`M${4.8 + x - y * 0.6} ${6 + y}h${w}l${-h * 0.6} ${h}h${-w}z`;
    return {
      dark: box(0, 14, 22, 1.2),
      light: on(0, 0, 22, 8),
      hole: on(3, 2, 8, 4),
      ring: on(14, 1.2, 5, 2) + on(14, 4.6, 5, 2),
    };
  },
  bottle: () => ({
    dark: box(3, 1, 3, 4.5),
    mid: 'M0 7q0-1.5 1.5-1.5h6q1.5 0 1.5 1.5v8h-9z',
    light: 'M1.2 7.5h1.6v6.3h-1.6z',
    ring: box(2.4, 3.6, 4.2, 1.9),
  }),
  box: () => ({
    dark: 'M6 7.6l6-2.6v7.4l-6 2.6z',
    mid: 'M0 5l6 2.6v7.4l-6-2.6z',
    light: 'M0 5l6-2.6 6 2.6-6 2.6z',
  }),
};

export const draw = (shape: ArticleShape, name = SAMPLES[shape]): Drawing => DRAW[shape](sizesOf(name));

/** What people call them, in the languages of the interface. */
const WORDS: [ArticleShape, string][] = [
  ['screw', 'vis|visserie|boulon|boulonnerie|screw|bolt'],
  ['nut', 'ecrou|nut'],
  ['washer', 'rondelle|washer'],
  ['insert', 'insert'],
  ['disc', 'aimant|magnet|disque|disc|disk|pile'],
  ['bearing', 'roulement|bearing'],
  ['spring', 'ressort|spring'],
  ['rod', 'axe|tige|goupille|rod|shaft|pin'],
  ['cable', 'cable|fil|cordon|wire|cord'],
  ['board', 'carte|electronique|module|capteur|board|electronic|sensor'],
  ['bottle', 'colle|flacon|vernis|resine|graisse|glue|bottle|varnish|resin|grease'],
];
const SIGNS = WORDS.map(([shape, words]) => [shape, new RegExp(String.raw`\b(?:${words})(?:es|s|x)?\b`)] as const);

/** The drawing that a new category starts with: what the first text that says something is about. */
export function guess(...texts: string[]): ArticleShape {
  for (const text of texts.map(plain)) {
    const found = SIGNS.find(([, sign]) => sign.test(text));
    if (found) return found[0];
  }
  return 'box';
}
