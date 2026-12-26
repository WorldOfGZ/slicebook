<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Article, ArticleCategory } from '@/api/client';
import { needing, shopOf } from '@/articles';
import UiButton from '@/components/UiButton.vue';
import { useMeasures } from '@/i18n/format';

/** An article as one reads it, under its name: what it costs, where it is bought, and who needs it. */
const props = defineProps<{
  article: Article;
  category?: ArticleCategory;
  currency?: string | null;
  editable: boolean;
}>();
const emit = defineEmits<{ edit: [] }>();
const { t } = useI18n();
const { each, money } = useMeasures();

const about = computed(() =>
  [props.category?.name, props.article.reference && t('articles.ref', { reference: props.article.reference })].filter(Boolean).join(', '),
);
const needed = computed(() => needing(props.article));
</script>

<template>
  <div class="card">
    <p v-if="about" class="muted about">{{ about }}</p>
    <p v-if="currency && article.each !== null" class="price">
      <strong>{{ t('complete.each', { price: each(article.each, currency) }) }}</strong>
      <span v-if="article.pack > 1" class="muted">
        {{ t('articles.pack_price', { price: money(article.price ?? 0, currency), n: article.pack }) }}
      </span>
    </p>
    <p v-else-if="currency" class="price">
      <strong class="unpriced">{{ t('complete.unpriced') }}</strong>
      <span class="muted">{{ t('articles.unpriced') }}</span>
    </p>
    <a v-if="article.link" :href="article.link" target="_blank" rel="noopener noreferrer">{{ shopOf(article.link) }}</a>
    <section>
      <h3>{{ t('articles.used', needed) }}</h3>
      <ul v-if="article.uses.length">
        <li v-for="use in article.uses" :key="use.project_id">
          <span class="muted">{{ t('complete.times', { n: use.quantity }) }}</span>
          <RouterLink :to="`/projects/${use.project_id}`">{{ use.project }}</RouterLink>
        </li>
      </ul>
      <p v-if="article.elsewhere" class="muted">{{ t('articles.elsewhere', { n: article.elsewhere }) }}</p>
    </section>
    <div v-if="editable"><UiButton @click="emit('edit')">{{ t('common.change') }}</UiButton></div>
  </div>
</template>

<style scoped>
.card {
  display: grid;
  gap: var(--space-4);
}

/* Right under the name */
.about {
  margin-top: calc(var(--space-4) * -1);
}

.muted {
  font-size: var(--text-sm);
}

.price {
  display: grid;
}

h3 {
  font-size: var(--text-md);
}

.price strong {
  font-size: var(--text-xl);
  font-weight: var(--weight-title);
  font-variant-numeric: tabular-nums;
}

.unpriced {
  color: var(--warning);
}

a {
  justify-self: start;
  overflow-wrap: anywhere;
}

section {
  display: grid;
  gap: var(--space-2);
}

ul {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: var(--space-1) var(--space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: grid;
  grid-template-columns: subgrid;
  grid-column: 1 / -1;
  align-items: baseline;
}

li .muted {
  font-variant-numeric: tabular-nums;
  text-align: right;
}
</style>
