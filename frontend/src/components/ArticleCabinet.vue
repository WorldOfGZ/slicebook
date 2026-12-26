<script setup lang="ts">
import { computed, useId } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Article, ArticleCategory } from '@/api/client';
import { labelOf, rowsOf } from '@/articles';
import { useMeasures } from '@/i18n/format';

import ArticlePicture from './ArticlePicture.vue';

/**
 * A cabinet of small drawers, one row for each category. A drawer says the size in large, and leaves
 * out what its row says already. It opens a card, or holds a control of whoever shows it.
 */
const props = defineProps<{
  articles: Article[];
  categories: ArticleCategory[];
  /** Without it, nobody works costs out: no drawer speaks of a price. */
  currency?: string | null;
  /** The one whose card is next to it, null when none is chosen. Without it, a card opens in a window. */
  current?: string | null;
  /** Those that stand out, because they were taken. */
  taken?: ReadonlySet<string>;
  /** In a window, under its title: rows are named above their drawers, whatever the screen. */
  inside?: boolean;
}>();
const emit = defineEmits<{ open: [article: Article] }>();
const slots = defineSlots<{
  category?(row: { category: ArticleCategory; count: number }): unknown;
  drawer?(row: { article: Article }): unknown;
}>();
const { t, locale } = useI18n();
const { each } = useMeasures();
const id = useId();

const rows = computed(() =>
  rowsOf(props.articles, props.categories, locale.value).map(({ category, articles }) => ({
    category,
    key: category?.id ?? 'none',
    name: category?.name ?? t('articles.no_category'),
    articles: articles.map((article) => ({
      article,
      ...labelOf(article.name, category?.name),
      shape: category?.shape ?? 'box',
      price: props.currency && article.each !== null ? each(article.each, props.currency) : '',
      unpriced: !!props.currency && article.each === null,
    })),
  })),
);
const opens = computed(() =>
  slots.drawer ? undefined : { type: 'button', 'aria-haspopup': props.current === undefined ? ('dialog' as const) : undefined },
);
const isOut = ({ id: one }: Article) => one === props.current || !!props.taken?.has(one);
</script>

<template>
  <div class="cabinet" :class="{ inside }">
    <section v-for="row in rows" :key="row.key" :aria-labelledby="`${id}-${row.key}`">
      <div class="about">
        <component :is="inside ? 'h3' : 'h2'" :id="`${id}-${row.key}`">{{ row.name }}</component>
        <span class="muted">{{ t('articles.count', row.articles.length) }}</span>
        <slot v-if="row.category" name="category" :category="row.category" :count="row.articles.length" />
      </div>
      <ul>
        <li v-for="{ article, label, detail, shape, price, unpriced } in row.articles" :key="article.id">
          <component
            :is="opens ? 'button' : 'div'"
            class="drawer"
            :class="{ out: isOut(article) }"
            v-bind="opens"
            :aria-pressed="opens && current !== undefined ? isOut(article) : undefined"
            v-on="opens ? { click: () => emit('open', article) } : {}"
          >
            <ArticlePicture :shape="shape" :name="article.name" />
            <span class="visually-hidden">{{ article.name }}</span>
            <span class="text" aria-hidden="true">
              <strong>{{ label }}</strong>
              <span v-if="detail">{{ detail }}</span>
            </span>
            <span v-if="price" class="muted">{{ price }}</span>
            <span v-else-if="unpriced" class="unpriced">{{ t('complete.unpriced') }}</span>
            <slot name="drawer" :article="article"><span class="handle" aria-hidden="true" /></slot>
          </component>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.cabinet {
  --narrowest: 6.875rem;

  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-4);
}

section {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-1);
}

.about {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-height: var(--touch);
}

/* Their drawers hold a control, which needs some width. */
.inside {
  --narrowest: 8.75rem;
}

.inside .about {
  min-height: var(--space-8);
}

h2,
h3 {
  min-width: 0;
  font-size: var(--text-md);
  overflow-wrap: anywhere;
  hyphens: auto;
}

.about .muted {
  flex: none;
}

ul {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(var(--narrowest), 1fr));
  gap: var(--space-1);
  margin: 0;
  padding: var(--space-1);
  /* The corners of the drawers follow those of the cabinet. */
  border-radius: calc(var(--radius-sm) + var(--space-1));
  background: var(--recess);
  list-style: none;
}

li {
  display: grid;
  min-width: 0;
}

.drawer {
  /* For the whole name, which is only read aloud */
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  min-width: 0;
  padding: var(--space-3);
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
  text-align: left;
}

button.drawer {
  cursor: pointer;
}

.drawer.out,
button.drawer:hover {
  background: var(--surface-hover);
}

.article {
  max-width: 8.25rem;
}

.text {
  display: grid;
  gap: 2px;
  /* Names are at the same height in a row, whatever they say. */
  margin-top: auto;
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

strong {
  font-size: var(--text-md);
  font-weight: var(--weight-title);
  line-height: 1.15;
}

.muted,
.unpriced {
  font-size: var(--text-sm);
  font-variant-numeric: tabular-nums;
}

.unpriced {
  color: var(--warning);
}

.handle {
  align-self: center;
  width: var(--space-10);
  height: 6px;
  border-radius: var(--radius-pill);
  background: var(--line-control);
}

.out .handle {
  background: var(--action);
}

@media (width >= 40rem) {
  .cabinet {
    --narrowest: 8.75rem;
  }

  .cabinet.inside {
    --narrowest: 10rem;
  }

  strong {
    font-size: var(--text-lg);
  }
}

@media (width >= 64rem) {
  .cabinet:not(.inside) section {
    grid-template-columns: 9.25rem minmax(0, 1fr);
    align-items: center;
    gap: var(--space-4);
  }

  .cabinet:not(.inside) .about {
    display: grid;
    gap: 0;
  }

  h2 {
    font-size: var(--text-lg);
    line-height: 1.2;
  }
}
</style>
