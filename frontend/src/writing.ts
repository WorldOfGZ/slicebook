/** What the buttons of the note editor do to a text. Nothing here knows about the page. */

/** A text, and what is selected in it. */
export interface Writing {
  text: string;
  start: number;
  end: number;
}

/** Put `insert` in place of what is between `from` and `to`, then select from `start` to `end`. */
export interface Edit {
  from: number;
  to: number;
  insert: string;
  start: number;
  end: number;
}

export type Mark = 'bold' | 'italic';
export type Block = 'heading' | 'list' | 'numbers' | 'quote';

const MARKS: Record<Mark, string> = { bold: '**', italic: '_' };
const BLOCKS: Record<Block, RegExp> = {
  heading: /^#{1,6} +/,
  list: /^[-*+] +/,
  numbers: /^\d+[.)] +/,
  quote: /^> ?/,
};
/** A line is one of these at a time. A quote can hold any of them. */
const KINDS = [BLOCKS.heading, BLOCKS.list, BLOCKS.numbers];

/** Put marks around the words that are selected, or take them away. */
export function mark({ text, start, end }: Writing, as: Mark): Edit {
  const sign = MARKS[as];
  // "** word **" is not bold: spaces stay outside.
  const words = text.slice(start, end).trim();
  const from = words ? text.indexOf(words, start) : start;
  const to = from + words.length;
  if (text.slice(0, from).endsWith(sign) && text.slice(to).startsWith(sign)) {
    const at = from - sign.length;
    return { from: at, to: to + sign.length, insert: words, start: at, end: at + words.length };
  }
  const inside = words.length >= 2 * sign.length && words.startsWith(sign) && words.endsWith(sign);
  const insert = inside ? words.slice(sign.length, -sign.length) : sign + words + sign;
  const first = inside ? from : from + sign.length;
  return { from, to, insert, start: first, end: first + (inside ? insert : words).length };
}

/** Turn the lines that are selected into titles, items or quotes, or back into plain ones. */
export function block({ text, start, end }: Writing, as: Block): Edit {
  const from = text.lastIndexOf('\n', start - 1) + 1;
  const next = text.indexOf('\n', end);
  const to = next < 0 ? text.length : next;
  const lines = text.slice(from, to).split('\n');
  const full = lines.filter((line) => line.trim());
  const undo = full.length > 0 && full.every((line) => BLOCKS[as].test(line.trimStart()));
  let number = 0;
  const changed = lines.map((line) => {
    // An empty line between two items separates them. Alone, it becomes the first one.
    if (!line.trim() && lines.length > 1) return line;
    const indent = /^\s*/.exec(line)?.[0] ?? '';
    let words = line.slice(indent.length);
    if (undo) return indent + words.replace(BLOCKS[as], '');
    if (as !== 'quote') for (const kind of KINDS) words = words.replace(kind, '');
    number += 1;
    const sign = { heading: '# ', list: '- ', numbers: `${number}. `, quote: '> ' }[as];
    return indent + sign + words;
  });
  const insert = changed.join('\n');
  const last = from + insert.length;
  // A cursor stays at the end of its line. Several lines stay selected, for another button.
  return { from, to, insert, start: start === end ? last : from, end: last };
}

/** Make a link of what is selected, and select what is still missing. */
export function link({ text, start, end }: Writing): Edit {
  const words = text.slice(start, end);
  const known = /^https?:\/\/\S+$/.test(words.trim());
  const address = known ? words.trim() : 'https://';
  const title = known ? '' : words;
  const insert = `[${title}](${address})`;
  if (!title) return { from: start, to: end, insert, start: start + 1, end: start + 1 };
  const at = start + title.length + 3;
  return { from: start, to: end, insert, start: at, end: at + address.length };
}

/** What Enter does in a list: one more item, or the end of the list on an empty one. */
export function enter({ text, start, end }: Writing): Edit | undefined {
  if (start !== end) return undefined;
  const from = text.lastIndexOf('\n', start - 1) + 1;
  const item = /^(\s*)(?:([-*+])|(\d+)([.)])) +/.exec(text.slice(from, start));
  if (!item) return undefined;
  const [marker, indent = '', bullet, number, sign] = item;
  if (from + marker.length === start && !text.slice(start).split('\n', 1)[0]?.trim()) {
    // An empty line, or what comes next would still belong to the last item.
    return { from, to: start, insert: '\n', start: from + 1, end: from + 1 };
  }
  const insert = `\n${indent}${bullet ?? `${Number(number) + 1}${sign}`} `;
  const at = start + insert.length;
  return { from: start, to: start, insert, start: at, end: at };
}
