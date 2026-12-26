/** Without its accents, capitals and spaces too many: how people type it does not matter. */
export const plain = (text: string): string =>
  text.normalize('NFD').replace(/\p{M}/gu, '').replace(/\s+/g, ' ').trim().toLowerCase();

/** What was typed, word by word. */
export const plainWords = (text: string): string[] => plain(text).split(' ').filter(Boolean);
