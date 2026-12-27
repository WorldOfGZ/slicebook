import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Articles, ArticleShape } from '@/api/client';
import { isSame, wordOf } from '@/articles';
import { isSized, SHAPES } from '@/drawings';

/** What an article can be: a category of theirs, or a usual one that is made with its first article. */
export interface Kind {
  value: string;
  name: string;
  shape: ArticleShape;
  /** What the name of an article starts or ends with, before its size. Without one, the whole name is asked. */
  word: string;
}
/** None of them: a category in their own words, or no category. */
export const OTHER = 'other';

/**
 * Their categories and the usual ones, by drawing: a nut is a nut to look at, whatever people call it. A
 * usual one goes as soon as a category has its drawing or its name.
 */
export function useKinds(list: () => Articles) {
  const { t, locale } = useI18n();
  return computed<Kind[]>(() => {
    const { articles, categories } = list();
    const usual = SHAPES.filter((shape) => shape !== 'box').map((shape) => ({
      value: shape as string,
      name: t(`articles.usual.${shape}`),
      shape,
      word: isSized(shape) ? t(`articles.words.${shape}`) : '',
    }));
    const own = categories.map(({ id, name, shape }) => {
      const names = articles.filter((one) => one.category_id === id).map((one) => one.name);
      const known = usual.find((one) => isSame(one.name, name));
      // Their word comes first: "Bolt M6 x 20" under Bolts.
      return { value: id, name, shape, word: isSized(shape) ? wordOf(name, names) || (known?.word ?? '') : '' };
    });
    const left = usual.filter((one) => !own.some(({ name, shape }) => shape === one.shape || isSame(name, one.name)));
    return [...own, ...left].sort(
      (a, b) => SHAPES.indexOf(a.shape) - SHAPES.indexOf(b.shape) || a.name.localeCompare(b.name, locale.value),
    );
  });
}
