import type { Print, Project } from '@/api/client';

import { type Chosen, madeOf, plateOf, printed } from './files';

/** A plate that came out well after prints that did not, at least in part. */
export interface Thread {
  file: string;
  /** Only when the file has several. */
  plate?: number;
  /** The first one first. The last one is good, and it alone. */
  tries: Print[];
}
/** What was not the same, besides the settings of the file. */
export interface Swap {
  subject: 'model' | 'printer' | 'filament';
  before: string;
  now: string;
}

/** Which plate of which file, or nothing when the print does not tell. */
function placeOf(project: Project, print: Print): { key: string; file: string; plate?: number } | undefined {
  const of = printed(project, print);
  if (!of) return undefined;
  const plates = of.version.details?.plates ?? [];
  const number = plateOf(plates, print)?.number;
  const { id, name: file } = of.file;
  if (plates.length < 2) return { key: id, file };
  return number === undefined ? undefined : { key: `${id}/${number}`, file, plate: number };
}

/** The tries that led to each plate of these prints, which are the last one first. Nothing for those that went well at once. */
export function threadsOf(project: Project, prints: readonly Print[]): Thread[] {
  const found = new Map<string, Thread>();
  for (const good of prints) {
    const place = good.result === 'success' ? placeOf(project, good) : undefined;
    if (!place || found.has(place.key)) continue;
    const { key, ...about } = place;
    const before = project.prints
      .slice(0, project.prints.findIndex(({ id }) => id === good.id))
      .filter((one) => placeOf(project, one)?.key === key);
    // A good one in between already had the answer.
    const failed = before.slice(before.findLastIndex(({ result }) => result === 'success') + 1);
    if (failed.length) found.set(key, { ...about, tries: [...failed, good] });
  }
  return [...found.values()].sort((a, b) => (a.plate ?? 0) - (b.plate ?? 0));
}

/** What one print and the next one say of themselves. What only one of them tells is no difference. */
export function swapsBetween(project: Project, before: Print, now: Print, names: (made: Chosen[]) => string): Swap[] {
  const model = (print: Print) => {
    const of = printed(project, print);
    return of ? names(madeOf(project, of)) : '';
  };
  const spools = ({ spools: used }: Print) => [...new Set(used.map(({ name }) => name))].sort().join(', ');
  const told: Swap[] = [
    { subject: 'model', before: model(before), now: model(now) },
    { subject: 'printer', before: before.printer, now: now.printer },
    { subject: 'filament', before: spools(before), now: spools(now) },
  ];
  return told.filter((one) => one.before && one.now && one.before !== one.now);
}
