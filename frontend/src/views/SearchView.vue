<script setup lang="ts">
import { onMounted, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, type SearchHit, unwrap } from '@/api/client';
import UiField from '@/components/UiField.vue';
import UiNotice from '@/components/UiNotice.vue';

/** Looks everywhere at once. The words are in the address, so that "back" finds them again. */
const PAUSE = 250;

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const { error, run } = useAction();

const words = ref(route.query.q?.toString() ?? '');
const hits = ref<SearchHit[]>();
let asked = 0;

async function search(): Promise<void> {
  const q = words.value.trim();
  asked += 1;
  const turn = asked;
  void router.replace({ query: q ? { q } : {} });
  if (!q) {
    hits.value = undefined;
    return;
  }
  await run(async () => {
    const found = await unwrap(api.GET('/api/v1/search', { params: { query: { q } } }));
    // An answer that comes late must not replace the one of the last words.
    if (turn === asked) hits.value = found;
  });
}

let waiting = 0;
watch(words, () => {
  clearTimeout(waiting);
  waiting = window.setTimeout(search, PAUSE);
});
onMounted(() => {
  if (words.value) void search();
});

const addressOf = ({ project_id, file_id }: SearchHit) => ({
  path: `/projects/${project_id}`,
  query: file_id ? { file: file_id } : {},
});
const describe = ({ kind, project }: SearchHit) =>
  kind === 'project' ? t('search.project') : t('search.in', { kind: t(`search.${kind}`), project });
</script>

<template>
  <h1>{{ t('search.title') }}</h1>
  <form role="search" @submit.prevent="search">
    <UiField
      v-model="words"
      :label="t('search.field')"
      :hint="t('search.hint')"
      type="search"
      maxlength="200"
      autocomplete="off"
      enterkeyhint="search"
    />
  </form>
  <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
  <div v-if="hits" class="results">
    <p class="muted" role="status">{{ hits.length ? t('search.found', hits.length) : t('search.none') }}</p>
    <ul>
      <li v-for="(hit, index) in hits" :key="index">
        <RouterLink :to="addressOf(hit)">
          <strong>{{ hit.title }}</strong>
          <span class="muted">{{ describe(hit) }}</span>
          <span v-if="hit.excerpt" class="excerpt">{{ hit.excerpt }}</span>
        </RouterLink>
      </li>
    </ul>
  </div>
</template>

<style scoped>
form,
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
