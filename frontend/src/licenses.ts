/** The licences that sites of models propose, as people write them. Any other one can be typed. */
export const LICENSES = [
  'CC0 1.0',
  'CC BY 4.0',
  'CC BY-SA 4.0',
  'CC BY-NC 4.0',
  'CC BY-NC-SA 4.0',
  'CC BY-ND 4.0',
  'CC BY-NC-ND 4.0',
  'GPL 3.0',
  'MIT',
] as const;

/** What is kept for "all rights reserved", which each language writes its own way. */
export const RESERVED = 'reserved';

/** Where a licence can be read. Most of them ask for this link next to the name of the author. */
export function deedOf(license: string): string | undefined {
  if (license === 'CC0 1.0') return 'https://creativecommons.org/publicdomain/zero/1.0/';
  if (license === 'GPL 3.0') return 'https://www.gnu.org/licenses/gpl-3.0.html';
  if (license === 'MIT') return 'https://opensource.org/license/mit';
  const creative = /^CC (BY(?:-NC)?(?:-SA|-ND)?) (\d\.\d)$/.exec(license);
  return creative
    ? `https://creativecommons.org/licenses/${creative[1]?.toLowerCase()}/${creative[2]}/`
    : undefined;
}

/** Whether a licence keeps the files to whoever got them, as far as its name tells. */
export const keepsFiles = (license: string): boolean =>
  license === RESERVED || /standard digital file/i.test(license);
