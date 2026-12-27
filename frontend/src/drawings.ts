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
  screw: 'M4 x 16',
  nut: 'M6',
  washer: 'M6',
  insert: 'M3 x 5.7',
  standoff: 'M3 x 15',
  disc: '12 x 4 mm',
  bearing: '608',
  spring: '8 x 22 mm',
  rod: '5 x 26 mm',
  cable: '',
  board: '',
  bottle: '',
  box: '',
};
export const SHAPES = Object.keys(SAMPLES) as ArticleShape[];

const THREADS = ['M2', 'M2.5', 'M3', 'M4', 'M5', 'M6', 'M8'];
/**
 * What is told from its neighbours by a size, with the sizes that printed objects often take: M3 for most of
 * them, M2.5 around electronics. They are the same in every language. Springs and rods have no usual size.
 */
export const SIZES: Partial<Record<ArticleShape, readonly string[]>> = {
  screw: [
    'M2 x 6', 'M2 x 8', 'M2 x 10', 'M2.5 x 5', 'M2.5 x 6', 'M2.5 x 8', 'M2.5 x 10', 'M2.5 x 12', 'M2.5 x 16', 'M3 x 6', 'M3 x 8', 'M3 x 10', 'M3 x 12', 'M3 x 16', 'M3 x 20', 'M3 x 25', 'M3 x 30',
    'M4 x 8', 'M4 x 10', 'M4 x 12', 'M4 x 16', 'M4 x 20', 'M4 x 25', 'M5 x 10', 'M5 x 16', 'M5 x 20', 'M5 x 25', 'M6 x 16', 'M6 x 20', 'M8 x 20',
  ],
  nut: THREADS,
  washer: THREADS,
  insert: ['M2 x 4', 'M2.5 x 4', 'M2.5 x 5.7', 'M3 x 4', 'M3 x 5.7', 'M4 x 8.1', 'M5 x 9.5', 'M6 x 12.7'],
  standoff: [
    'M2 x 5', 'M2 x 10', 'M2.5 x 5', 'M2.5 x 6', 'M2.5 x 8', 'M2.5 x 10', 'M2.5 x 11', 'M2.5 x 12', 'M2.5 x 15', 'M2.5 x 20',
    'M3 x 5', 'M3 x 6', 'M3 x 8', 'M3 x 10', 'M3 x 12', 'M3 x 15', 'M3 x 20', 'M3 x 25', 'M3 x 30', 'M4 x 10', 'M4 x 20',
  ],
  disc: ['5 x 2 mm', '6 x 2 mm', '6 x 3 mm', '8 x 2 mm', '8 x 3 mm', '10 x 2 mm', '10 x 3 mm', '12 x 3 mm', '15 x 3 mm', '20 x 3 mm'],
  bearing: ['608', '623', '624', '625', '626', '688', '6001'],
  spring: [],
  rod: [],
};
export const isSized = (shape: ArticleShape): shape is Exclude<ArticleShape, 'cable' | 'board' | 'bottle' | 'box'> => shape in SIZES;

/** A path whose numbers are not longer than what an eye can see. */
const path = (parts: TemplateStringsArray, ...values: number[]): string =>
  parts.reduce((text, part, at) => `${text}${Math.round((values[at - 1] ?? 0) * 100) / 100}${part}`);
const box = (x: number, y: number, w: number, h: number) => path`M${x} ${y}h${w}v${h}h${-w}z`;
/** A circle that lies on the table. */
const FLAT = 0.4;
const disc = (cx: number, cy: number, r: number) =>
  path`M${cx - r} ${cy}a${r} ${r * FLAT} 0 1 0 ${2 * r} 0a${r} ${r * FLAT} 0 1 0 ${-2 * r} 0z`;
/** Something round, seen from above: its side and its top. */
function drum({ floor }: Room, across: number, high: number) {
  const r = across / 2;
  const y = floor - 0.2 - r * FLAT - high;
  const box: Box = { wide: across, top: y - r * FLAT, bottom: floor - 0.2 };
  return { r, y, box, dark: path`M0 ${y}v${high}a${r} ${r * FLAT} 0 0 0 ${across} 0v${-high}z`, light: disc(r, y, r) };
}
const repeat = (times: number, one: (at: number) => string) => Array.from({ length: Math.max(0, times) }, (_, at) => one(at)).join('');

/** What it is drawn in: a drawer, which cuts what is too long for it, or as many times that as it needs. */
interface Room {
  floor: number;
  wide: number;
  most(value: number, limit: number): number;
}
/** What a drawing takes of its room. */
interface Box {
  wide: number;
  top: number;
  bottom: number;
}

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

const DRAW: Record<ArticleShape, (sizes: Sizes, room: Room) => Drawing & { box: Box }> = {
  screw({ metric, first, second }, { most, floor, wide }) {
    const d = most(metric || first || 4, 8);
    const long = most(second || 12, 32 - (32 * d) / wide);
    const r = d * 0.8;
    const y = floor - 1 - r;
    return {
      box: { wide: d + long, top: y - r, bottom: y + r },
      mid: box(0, y - r, d, 2 * r) + box(d, y - d / 2, long, d),
      light: box(0, y - r, d, 0.6 * r) + box(d, y - d / 2, long, d * 0.3),
      marks: repeat(Math.floor(long) - 1, (at) => path`M${d + 1 + at} ${y - d / 2}l-0.5 ${d}`),
    };
  },
  nut({ metric, first }, { most, floor }) {
    const d = most(metric || first || 5, 12);
    const across = (1.6 * d + 0.7) * 1.155;
    const high = 0.8 * d;
    const [q, deep] = [across / 4, across * 0.433 * FLAT];
    const y = floor - 0.2 - deep - high;
    return {
      box: { wide: across, top: y - deep, bottom: floor - 0.2 },
      dark: path`M0 ${y}l${q} ${deep}v${high}l${-q} ${-deep}zM${across} ${y}l${-q} ${deep}v${high}l${q} ${-deep}z`,
      mid: box(q, y + deep, 2 * q, high),
      light: path`M0 ${y}l${q} ${-deep}h${2 * q}l${q} ${deep}l${-q} ${deep}h${-2 * q}z`,
      hole: disc(across / 2, y, d / 2),
    };
  },
  washer({ metric, first }, room) {
    const d = room.most(metric || first || 5, 14);
    const { r, y, box, dark, light } = drum(room, 2.1 * d + 0.5, 0.15 * d + 0.3);
    return { box, dark, light, hole: disc(r, y, d * 0.53) };
  },
  insert({ metric, first, second }, { most, floor }) {
    // "M3 x 5.7" gives its thread and its length, "6.3 x 7" its own size.
    const thread = most(metric || 3, 8);
    const wide = most(first && first !== metric ? first : thread * 2, 16);
    const high = most(second || thread * 1.55, 14);
    const top = floor - 1 - high;
    return {
      box: { wide, top, bottom: floor - 1 },
      mid: box(0, top, wide, high),
      light: box(0, top, wide, high * 0.25),
      ring: box(0, top + high * 0.42, wide, high * 0.16),
      marks: repeat(Math.floor(wide / 0.8) - 1, (at) => path`M${1.2 + at * 0.8} ${top}l-0.9 ${high}`),
    };
  },
  standoff({ metric, first, second }, { most, floor, wide }) {
    // A hexagon that lies on one of its sides, turned a little: two of its faces, and the hole of its end.
    const d = most(metric || first || 3, 8);
    const high = 1.6 * d + 0.7;
    const [half, deep] = [high / 2, high * 0.23];
    const long = most(second || 12, 32 - (32 * (2 * deep + 0.6)) / wide);
    const y = floor - 1 - high;
    const end = long + deep;
    return {
      box: { wide: end + deep, top: y, bottom: y + high },
      dark: path`M0 ${y + half}h${long}l${deep / 2} ${half}h${-long}z`,
      mid: path`M0 ${y + half}h${long}l${deep / 2} ${-half}h${-long}z`,
      light: path`M${long} ${y + half}l${deep / 2} ${-half}h${deep}l${deep / 2} ${half}l${-deep / 2} ${half}h${-deep}z`,
      hole: path`M${end - d * 0.2} ${y + half}a${d * 0.2} ${d / 2} 0 1 0 ${d * 0.4} 0a${d * 0.2} ${d / 2} 0 1 0 ${-d * 0.4} 0z`,
    };
  },
  disc({ first, second }, room) {
    const { box, dark, light } = drum(room, room.most(first || 8, 26), room.most(second || 3, 5));
    return { box, dark, light };
  },
  bearing(_, room) {
    const { r, y, box, dark, light } = drum(room, 22, 7);
    return { box, dark, light, ring: disc(r, y, 7.6), hole: disc(r, y, 4) };
  },
  spring({ first, second }, { most, floor }) {
    const wide = most(first || 7, 13);
    const long = most(second || 18, 30);
    const turns = Math.max(3, Math.round(long / 2.8));
    const step = (long - 1) / turns;
    const half = (from: number, to: number, start: number) =>
      repeat(turns, (at) => path`M${0.6 + (at + start) * step} ${from}L${0.6 + (at + start + 0.5) * step} ${to}`);
    const low = floor - 1.5;
    return { box: { wide: long, top: low - wide, bottom: low }, back: half(low, low - wide, 0.5), wire: half(low - wide, low, 0) };
  },
  rod({ metric, first, second }, { most, floor }) {
    const d = most(metric || first || 5, 13);
    const long = most(second || 26, 29);
    const y = floor - 1 - d;
    const [rx, ry] = [d * 0.2, d / 2];
    return {
      box: { wide: long + rx, top: y, bottom: y + d },
      mid: path`M${rx} ${y}H${long}v${d}H${rx}a${rx} ${ry} 0 0 1 0 ${-d}z`,
      light: box(rx, y + d * 0.12, long - rx, d * 0.22),
      ring: path`M${long} ${y}a${rx} ${ry} 0 1 0 0 ${d}a${rx} ${ry} 0 1 0 0 ${-d}z`,
    };
  },
  cable: () => ({
    box: { wide: 29.5, top: 4.4, bottom: 15.3 },
    back: disc(11, 11.5, 9.5) + disc(11, 9.3, 9.5),
    wire: `${disc(11, 10.4, 9.5)}${disc(11, 8.2, 9.5)}M20.5 10.4c3 .5 4 4 9 3.6`,
  }),
  board() {
    const on = (x: number, y: number, w: number, h: number) =>
      path`M${4.8 + x - y * 0.6} ${6 + y}h${w}l${-h * 0.6} ${h}h${-w}z`;
    return {
      box: { wide: 26.8, top: 6, bottom: 15.2 },
      dark: box(0, 14, 22, 1.2),
      light: on(0, 0, 22, 8),
      hole: on(3, 2, 8, 4),
      ring: on(14, 1.2, 5, 2) + on(14, 4.6, 5, 2),
    };
  },
  bottle: () => ({
    box: { wide: 9, top: 1, bottom: 15 },
    dark: box(3, 1, 3, 4.5),
    mid: 'M0 7q0-1.5 1.5-1.5h6q1.5 0 1.5 1.5v8h-9z',
    light: 'M1.2 7.5h1.6v6.3h-1.6z',
    ring: box(2.4, 3.6, 4.2, 1.9),
  }),
  box: () => ({
    box: { wide: 12, top: 2.4, bottom: 15 },
    dark: 'M6 7.6l6-2.6v7.4l-6 2.6z',
    mid: 'M0 5l6 2.6v7.4l-6-2.6z',
    light: 'M0 5l6-2.6 6 2.6-6 2.6z',
  }),
};

/** Of a drawer. */
const [WIDE, HIGH] = [32, 16];

function drawIn(shape: ArticleShape, name: string, times: number): { drawing: Drawing; box: Box; cut: boolean } {
  let cut = false;
  const most = (value: number, limit: number) => {
    cut ||= value > limit * times;
    return Math.min(value, limit * times);
  };
  const { box, ...drawing } = DRAW[shape](sizesOf(name), { floor: HIGH * times, wide: WIDE * times, most });
  return { drawing, box, cut };
}

export const draw = (shape: ArticleShape, name = SAMPLES[shape]): Drawing => drawIn(shape, name, 1).drawing;

/** What a drawing takes with the lines around it: from where, how wide and how high. */
const around = ({ wide, top, bottom }: Box) => ({ top: top - 0.6, wide: wide + 0.6, high: bottom - top + 1.2 });

/** The same without the room over it, for a line of a list: as wide as in its drawer. */
export function drawLow(shape: ArticleShape, name = SAMPLES[shape]): { drawing: Drawing; view: string } {
  const { drawing, box } = drawIn(shape, name, 1);
  const { top, high } = around(box);
  return { drawing, view: `0 ${top} ${WIDE} ${high}` };
}

/** Those whose name gives a size, once it has as many numbers as it takes. */
const TOLD: Partial<Record<ArticleShape, (sizes: Sizes) => number>> = {
  screw: ({ second }) => second,
  nut: ({ metric, first }) => metric || first,
  washer: ({ metric, first }) => metric || first,
  insert: ({ second }) => second,
  standoff: ({ second }) => second,
  disc: ({ second }) => second,
  spring: ({ second }) => second,
  rod: ({ second }) => second,
};
/** As much as a sheet of paper is wide, in drawers. */
const PAPER = 5;

/**
 * For paper, in millimetres: what the name gives the size of is as large as in the hand, so that a screw can
 * be laid on its drawing. The rest looks as in its drawer, and so does what is wider than the paper.
 */
export function drawReal(shape: ArticleShape, name: string): { drawing: Drawing; view: string; wide: number; high: number; real: boolean } {
  const told = !!TOLD[shape]?.(sizesOf(name));
  const tries = Array.from({ length: told ? PAPER : 0 }, (_, at) => drawIn(shape, name, at + 1));
  const whole = tries.find(({ cut }) => !cut);
  const { drawing, box } = whole ?? drawIn(shape, name, 1);
  const { top, wide, high } = around(box);
  return { drawing, view: `0 ${top} ${wide} ${high}`, wide, high, real: !!whole };
}

/** What people call them, in the languages of the interface. */
const WORDS: [ArticleShape, string][] = [
  ['screw', 'vis|visserie|boulon|boulonnerie|screw|bolt'],
  ['nut', 'ecrou|nut'],
  ['washer', 'rondelle|washer'],
  ['insert', 'insert'],
  ['standoff', 'entretoise|standoff|spacer'],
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
