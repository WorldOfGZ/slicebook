import type { ProjectFile } from '@/api/client';

/** The same rule as the server: a sliced 3MF has two extensions (storage/names.py). */
export function split(name: string): [stem: string, extension: string] {
  const [, stem = name, extension = ''] = /^(.+?)(\.gcode\.3mf|\.[a-z\d]{1,12})$/i.exec(name) ?? [];
  return [stem, extension.toLowerCase()];
}

/** What people and browsers add to the name of a new version. */
const ADDED = /[ ._-]+(v|ver|version|rev)[ ._-]*\d+$|[ ._-]*\(\d+\)$|[ ._-]+(copy|copie|final|finale|new|old)$/i;

/** A name without that: "Arm_v3 (1).stl" is the arm. */
function core(name: string): string {
  let [stem] = split(name);
  for (let shorter = stem.replace(ADDED, ''); shorter && shorter !== stem; shorter = stem.replace(ADDED, '')) {
    stem = shorter;
  }
  return stem.normalize('NFC').toLocaleLowerCase().replace(/[ ._-]+/g, ' ').trim();
}

const key = (name: string) => name.normalize('NFC').toLocaleLowerCase();

/** How much two names look like each other, from 0 to 1, by the pairs of letters they share. */
function likeness(a: string, b: string): number {
  const pairs = (text: string) => new Set(Array.from({ length: text.length - 1 }, (_, i) => text.slice(i, i + 2)));
  const [one, two] = [pairs(core(a)), pairs(core(b))];
  return (2 * [...one].filter((pair) => two.has(pair)).length) / (one.size + two.size || 1);
}

export interface Destinations {
  /** The files that can get this one as a version, the closest name first. */
  files: ProjectFile[];
  /** The one with this very name: the server only keeps one. */
  same?: ProjectFile;
  /** The one that this is probably a version of. */
  likely?: ProjectFile;
}

/** Where a file that is about to be sent can go. Only the obvious is proposed: people decide. */
export function destinations(name: string, files: readonly ProjectFile[]): Destinations {
  const [, extension] = split(name);
  const fitting = files
    .filter((file) => split(file.name)[1] === extension)
    .sort((a, b) => likeness(b.name, name) - likeness(a.name, name));
  const same = fitting.find((file) => key(file.name) === key(name));
  const close = fitting.filter((file) => core(file.name) === core(name));
  return { files: fitting, same, likely: same ?? (close.length === 1 ? close[0] : undefined) };
}
