<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute } from 'vue-router';

import { useAction } from '@/api/action';
import type { SearchHit } from '@/api/client';
import FileName from '@/components/FileName.vue';
import UiNotice from '@/components/UiNotice.vue';
import { addressOf, find, useDescription } from '@/search';

/** Everything that holds the words of the address. They are typed in the bar at the top. */
const { t } = useI18n();
const route = useRoute();
const describe = useDescription();
const { error, run } = useAction();

const words = computed(() => route.query.q?.toString().trim() ?? '');
const hits = ref<SearchHit[]>();

watch(
  words,
  async (q) => {
    hits.value = undefined;
    if (!q) return;
    await run(async () => {
      const found = await find(q);
      if (q === words.value) hits.value = found;
    });
  },
  { immediate: true },
);
</script>

<template>
  <h1>{{ t('search.title') }}</h1>
  <p v-if="!words" class="muted">{{ t('search.hint') }}</p>
  <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
  <div v-if="words && hits" class="results">
    <p role="status">
      {{ hits.length ? t('search.found_for', { q: words }, hits.length) : t('search.none_for', { q: words }) }}
    </p>
    <ul>
      <li v-for="(hit, index) in hits" :key="index">
        <RouterLink :to="addressOf(hit)">
          <strong><FileName :name="hit.title" /></strong>
          <span class="muted">{{ describe(hit) }}</span>
          <span v-if="hit.excerpt" class="excerpt">{{ hit.excerpt }}</span>
        </RouterLink>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.results {
  max-width: 44rem;
}

ul {
  margin: var(--space-2) 0 0;
  padding: 0;
  border-bottom: 1px solid var(--line);
  list-style: none;
}

a {
  display: grid;
  padding-block: var(--space-3);
  border-top: 1px solid var(--line);
  overflow-wrap: anywhere;
  text-decoration: none;
}

a:hover strong {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

strong {
  font-weight: var(--weight-strong);
}

.muted,
.excerpt {
  font-size: var(--text-sm);
}
</style>
