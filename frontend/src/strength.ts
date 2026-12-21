/** How hard a password is to guess. Worked out in this browser: the password is not sent for it. */

/** The shortest password that the API accepts. */
export const MIN_LENGTH = 8;

export const LEVELS = ['weak', 'medium', 'strong'] as const;
export type Level = (typeof LEVELS)[number];

type Estimate = (password: string, known: string[]) => Level;

/** The score of the estimator, from 0 to 4. */
const SCORES: Level[] = ['weak', 'weak', 'medium', 'medium', 'strong'];

/**
 * Get the estimator and its lists of common passwords and words. They are heavy, so they are only
 * fetched by someone who chooses a password, with the words of their language.
 */
export async function loadEstimate(locale: string): Promise<Estimate> {
  const [{ ZxcvbnFactory }, common, words] = await Promise.all([
    import('@zxcvbn-ts/core'),
    import('@zxcvbn-ts/language-common'),
    locale === 'fr' ? import('@zxcvbn-ts/language-fr') : import('@zxcvbn-ts/language-en'),
  ]);
  const estimator = new ZxcvbnFactory({
    graphs: common.adjacencyGraphs,
    dictionary: { ...common.dictionary, ...words.dictionary },
  });
  return (password, known) => SCORES[estimator.check(password, known).score] ?? 'weak';
}
