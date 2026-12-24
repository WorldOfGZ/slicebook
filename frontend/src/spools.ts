import type { Spool } from '@/api/client';

/** Under this weight, in grams, a spool will not make a large object any more. */
const LOW = 100;
/** Under this one, a colour is drawn a little lighter: black would hide the shape of the spool. */
const DARKEST = 40;
/** How different its channels are when a colour is more than a grey. */
const COLOURED = 24;

const channels = (color: string) => [1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16));

/** The colour to draw a filament with. Pale when its manager does not say it. */
export function drawnColor(color: string | null): string {
  if (!color) return '#e4e7e8';
  return Math.max(...channels(color)) < DARKEST ? '#3b3b3b' : color;
}

export const isLow = ({ left }: Spool) => left !== null && left < LOW;

/** How full it looks, from 0 to 1. A spool whose weight is unknown is drawn full. */
export const shareOf = ({ left, full }: Pick<Spool, 'left' | 'full'>) =>
  left === null ? 1 : Math.min(1, Math.max(0, left / (full || 1000)));

type Named = Pick<Spool, 'id' | 'name' | 'brand'>;
const withoutBrand = ({ name, brand }: Named) =>
  brand && name.startsWith(`${brand} `) ? name.slice(brand.length + 1) : name;

/**
 * Names without what all those of a brand start with: "SnapSpeed Black" next to "SnapSpeed Red" is
 * "Black". The brand and these words are said once, above.
 */
export function shortNames(spools: readonly Named[]): { names: Map<string, string>; common: string[] } {
  const names = new Map<string, string>();
  const common: string[] = [];
  for (const [brand, own] of Map.groupBy(spools, (one) => one.brand)) {
    const words = own.map((one) => withoutBrand(one).split(' '));
    const [first = []] = words;
    let shared = 0;
    // Several names are needed to tell what they share, and each keeps a word at least.
    if (new Set(own.map(withoutBrand)).size > 1) {
      while (words.every((one) => one.length > shared + 1 && one[shared] === first[shared])) shared += 1;
    }
    own.forEach((one, at) => names.set(one.id, words[at]?.slice(shared).join(' ') ?? one.name));
    const said = [brand, ...first.slice(0, shared)].filter(Boolean).join(' ');
    if (said) common.push(said);
  }
  return { names, common };
}

const byNumber = new Intl.Collator(undefined, { numeric: true });
const inOrder = (spools: readonly Spool[]) => spools.toSorted((a, b) => byNumber.compare(a.id, b.id));

/** A place whatever the way it was typed: "Étagère 1", "etagere 1 "... */
const samePlace = ({ location }: Spool) =>
  (location ?? '').normalize('NFD').replace(/\p{M}/gu, '').replace(/\s+/g, ' ').trim().toLowerCase();

/** How most of its spools write a place. */
function nameOf(own: readonly Spool[]): string | null {
  const ways = [...Map.groupBy(own, ({ location }) => location?.trim() || null)];
  return ways.reduce((most, one) => (one[1].length > most[1].length ? one : most))[0];
}

/** The spools of each place, as people number their shelves. Those without a place come last. */
export function byPlace(spools: readonly Spool[]): { place: string | null; spools: Spool[] }[] {
  return [...Map.groupBy(inOrder(spools), samePlace).values()]
    .map((own) => ({ place: nameOf(own), spools: own }))
    .sort((a, b) => Number(a.place === null) - Number(b.place === null) || byNumber.compare(a.place ?? '', b.place ?? ''));
}

/** Whether their manager knows where some of them are. */
export const havePlaces = (spools: readonly Spool[]) => spools.some((one) => samePlace(one));

/** Around the colour wheel, then from white to black. */
export function byColor(spools: readonly Spool[]): Spool[] {
  const rank = ({ color }: Spool): [number, number] => {
    if (!color) return [2, 0];
    const [red = 0, green = 0, blue = 0] = channels(color);
    const [most, least] = [Math.max(red, green, blue), Math.min(red, green, blue)];
    const spread = most - least;
    if (spread < COLOURED) return [1, -most];
    const side =
      most === red ? ((green - blue) / spread + 6) % 6
      : most === green ? (blue - red) / spread + 2
      : (red - green) / spread + 4;
    return [0, side];
  };
  const ranks = new Map(spools.map((one) => [one.id, rank(one)]));
  const at = (one: Spool, index: 0 | 1) => ranks.get(one.id)?.[index] ?? 0;
  return inOrder(spools).sort((a, b) => at(a, 0) - at(b, 0) || at(a, 1) - at(b, 1));
}

/** The emptiest first. */
export const byWeight = (spools: readonly Spool[]) =>
  inOrder(spools).sort((a, b) => (a.left ?? Infinity) - (b.left ?? Infinity));

/** Another spool of the same filament, to go on with: the fullest one. */
export function spareOf(spool: Spool, spools: readonly Spool[]): Spool | undefined {
  return spools
    .filter(
      (one) =>
        one.id !== spool.id && one.name === spool.name && one.material === spool.material &&
        one.color === spool.color && !isLow(one),
    )
    .sort((a, b) => (b.left ?? 0) - (a.left ?? 0))[0];
}
