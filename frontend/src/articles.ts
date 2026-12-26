import type { Article, ArticleCategory } from '@/api/client';
import { plain, plainWords } from '@/plain';

/** What is bought ready made, and shared by every project. */

/** As many as an object may take of one. */
export const MOST = 9999;

const joined = (text: string) => plain(text).replaceAll('\u00d7', 'x').replaceAll(' ', '');
/** Whether two names are the same one for the server: "Ecrou M4 x 8" and "ecrou M4x8" are. */
export const isSame = (a: string, b: string): boolean => joined(a) === joined(b);

const NUMBER = String.raw`\d+(?:[.,]\d+)?`;
const BY = String.raw`(?: ?[x\u00d7] ?${NUMBER})`;
const SIZE = new RegExp(String.raw`(?<![\w.,])(?:M${NUMBER}${BY}*|${NUMBER}${BY}+)(?: ?mm)?(?!\w)`, 'i');
const stem = (word?: string) => plain(word ?? '').replace(/(?<=..)[sx]$/, '');

/**
 * What a drawer says in large, and in small under it. Its row names the category already: what comes
 * first is what makes the article different from its neighbours, its size.
 */
export function labelOf(name: string, category = ''): { label: string; detail: string } {
  const words = name.split(/\s+/).filter(Boolean);
  const own = category.split(/\s+/).filter(Boolean);
  const isOwn = (some: string[]) => own.length > 0 && own.every((word, at) => stem(word) === stem(some[at]));
  // "Vis M3 x 12" under Vis, "M3 x 12 screw" under Screws
  const kept =
    words.length <= own.length ? words
    : isOwn(words) ? words.slice(own.length)
    : isOwn(words.slice(-own.length)) ? words.slice(0, -own.length)
    : words;
  const text = kept.join(' ');
  const size = SIZE.exec(text)?.[0];
  if (!size) return { label: text, detail: '' };
  const detail = text.replace(size, ' ').replace(/\s+/g, ' ').replace(/^[\s,;]+|[\s,;]+$/g, '');
  return { label: size, detail };
}

/** Whether an article is one of those that someone looks for, by its name, its reference or its category. */
export function finds(query: string, article: Article, category?: ArticleCategory): boolean {
  const said = plain([article.name, article.reference, category?.name].join(' ')).replaceAll('\u00d7', 'x');
  // "m3x12" is "M3 x 12".
  const close = joined(said);
  return plainWords(query.replaceAll('\u00d7', 'x')).every((word) => said.includes(word) || close.includes(word));
}

export interface Row {
  category: ArticleCategory | undefined;
  articles: Article[];
}
/** One row for each category, by name, and at the end the articles that have none. "M10" comes after "M3". */
export function rowsOf(articles: readonly Article[], categories: readonly ArticleCategory[], locale: string): Row[] {
  const byName = (a: { name: string }, b: { name: string }) => a.name.localeCompare(b.name, locale, { numeric: true });
  return [...[...categories].sort(byName), undefined]
    .map((category) => ({
      category,
      articles: articles.filter((one) => one.category_id === (category?.id ?? null)).sort(byName),
    }))
    .filter((row) => row.articles.length);
}

/** How many projects take it, those that one does not see included. */
export const needing = ({ uses, elsewhere }: Article): number => uses.length + elsewhere;

/** The name of a shop, as people know it. */
export const shopOf = (link: string): string => (link.split('/')[2] ?? '').replace(/^www\./, '');
