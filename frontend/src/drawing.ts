import { read, write } from './storage';

/**
 * Objects that are drawn without a click. One may take the page away with it, for want of memory:
 * the browser then starts the page again, which would draw the same one, and so on. What was not
 * finished is written down first, and nobody draws it by itself at the next visit.
 */
const KEY = 'slicebook.drawing';
const MEMORY = 20;

const noted = () => new Set((read(KEY) ?? '').split(',').filter(Boolean));
const note = (all: Set<string>) => write(KEY, [...all].slice(-MEMORY).join(',') || null);

/** Those of this page, to leave alone what another tab is drawing. */
const mine = new Set<string>();

/** What took a page away, or what another tab is drawing now. */
export const interrupted = (): ReadonlySet<string> => {
  const all = noted();
  for (const one of mine) all.delete(one);
  return all;
};

export function begin(key: string): void {
  mine.add(key);
  note(noted().add(key));
}

/** Drawn, or given up: whatever happened, the page is still there. */
export function end(key: string): void {
  if (!mine.delete(key)) return;
  const all = noted();
  all.delete(key);
  note(all);
}

// Someone who closes the page while an object is drawn says nothing about it.
window.addEventListener('pagehide', () => [...mine].forEach(end));
