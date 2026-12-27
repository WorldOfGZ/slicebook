<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Article, type ArticleCategory, type Articles, unwrap } from '@/api/client';
import { finds } from '@/articles';
import ArticleCabinet from '@/components/ArticleCabinet.vue';
import UiButton from '@/components/UiButton.vue';
import UiClose from '@/components/UiClose.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiFind from '@/components/UiFind.vue';
import UiNotice from '@/components/UiNotice.vue';
import { useScreen } from '@/screen';
import { useSession } from '@/stores/session';

import ArticleCard from './ArticleCard.vue';
import ArticleDialog from './ArticleDialog.vue';
import CategoryDialog from './CategoryDialog.vue';

/** What is bought ready made, the same for every project (docs/adr/0048). */
const { t, locale } = useI18n();
const session = useSession();
const { busy, error, run } = useAction();
const editable = computed(() => session.account?.role !== 'viewer');

const list = ref<Articles>();
const load = () =>
  run(async () => {
    list.value = await unwrap(api.GET('/api/v1/articles'));
  });
void load();

const categoryOf = (article?: Article) => list.value?.categories.find(({ id }) => id === article?.category_id);
const query = ref('');
const shown = computed(() => (list.value?.articles ?? []).filter((one) => finds(query.value, one, categoryOf(one))));

/** Nothing is chosen for people: beside the drawers, what has no price is said in words until they open one. */
const beside = useScreen('(width >= 80rem)');
const current = ref<string>();
const chosen = computed(() => list.value?.articles.find(({ id }) => id === current.value));
const reading = ref(false);
function show(article: Article): void {
  // A second click puts the card away.
  current.value = beside.value && current.value === article.id ? undefined : article.id;
  reading.value = !beside.value;
}
const unpriced = computed(() =>
  list.value?.currency
    ? list.value.articles.filter(({ each }) => each === null).sort((a, b) => a.name.localeCompare(b.name, locale.value, { numeric: true }))
    : [],
);

const describing = ref(false);
const edited = ref<Article>();
function edit(article?: Article): void {
  edited.value = article;
  describing.value = true;
}
/** What was just written is what one wants to see, whatever was looked for. */
async function onSaved({ id }: Article): Promise<void> {
  const before = query.value;
  await load();
  // What someone typed meanwhile is the next thing to look for.
  if (query.value === before && !shown.value.some((one) => one.id === id)) query.value = '';
  current.value = id;
}
async function onDeleted(): Promise<void> {
  reading.value = false;
  current.value = undefined;
  await load();
}

const category = ref<{ category: ArticleCategory; count: number }>();

/** The page has the button of a new article next to its title, except on a phone. */
const wide = useScreen('(width >= 40rem)');
defineExpose({
  /** Until the list is there, most have one: the button does not come and go from one view to the other. */
  filled: computed(() => (list.value ? !!list.value.articles.length : !error.value)),
  describe: () => edit(),
});
</script>

<template>
  <div v-if="list?.articles.length" class="tools">
    <UiFind v-model="query" :label="t('articles.find')" :hint="t('articles.find_hint')" />
    <UiButton v-if="editable && !wide" variant="primary" @click="edit()">{{ t('articles.new') }}</UiButton>
  </div>
  <UiNotice v-if="error" kind="danger">
    {{ t(`errors.${error}`) }}
    <UiButton v-if="!list" :busy="busy" @click="load">{{ t('common.retry') }}</UiButton>
  </UiNotice>
  <UiEmpty v-if="list?.articles.length === 0" :title="t('articles.empty')" :text="t('articles.empty_text')">
    <UiButton v-if="editable" variant="primary" @click="edit()">{{ t('articles.new') }}</UiButton>
  </UiEmpty>

  <div v-else-if="list" class="room">
    <div>
      <ArticleCabinet
        :articles="shown"
        :categories="list.categories"
        :currency="list.currency"
        :current="beside ? (chosen?.id ?? null) : undefined"
        @open="show"
      >
        <template v-if="editable" #category="row">
          <button
            type="button"
            class="link"
            :aria-label="t('common.action_on', { action: t('common.change'), subject: row.category.name })"
            @click="category = row"
          >
            {{ t('common.change') }}
          </button>
        </template>
      </ArticleCabinet>
      <p class="muted" role="status">{{ shown.length ? '' : t('articles.none') }}</p>
    </div>
    <aside v-if="beside" :aria-label="t(chosen ? 'articles.card' : 'articles.title')">
      <template v-if="chosen">
        <div class="head">
          <h2 aria-live="polite">{{ chosen.name }}</h2>
          <UiClose @click="current = undefined" />
        </div>
        <ArticleCard :article="chosen" :category="categoryOf(chosen)" :currency="list.currency" :editable="editable" @edit="edit(chosen)" />
      </template>
      <template v-else>
        <h2>{{ t('articles.count', list.articles.length) }}</h2>
        <p class="muted">{{ t('articles.choose') }}</p>
        <section v-if="unpriced.length">
          <h3>{{ t('articles.no_price', unpriced.length) }}</h3>
          <ul>
            <li v-for="one in unpriced" :key="one.id">
              <button type="button" class="link" @click="show(one)">{{ one.name }}</button>
            </li>
          </ul>
        </section>
      </template>
    </aside>
  </div>

  <UiDialog v-if="!beside && chosen" v-model:open="reading" :title="chosen.name">
    <ArticleCard :article="chosen" :category="categoryOf(chosen)" :currency="list?.currency" :editable="editable" @edit="edit(chosen)" />
  </UiDialog>
  <ArticleDialog
    v-if="describing && list"
    v-model:open="describing"
    :article="edited"
    :list="list"
    @saved="onSaved"
    @deleted="onDeleted"
  />
  <CategoryDialog
    v-if="category"
    :open="!!category"
    v-bind="category"
    @update:open="category = undefined"
    @changed="load"
  />
</template>

<style scoped>
.tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.find {
  flex: 0 1 20rem;
}

.tools .button {
  --button-side: var(--space-4);

  flex: none;
}

.link {
  padding: 0;
  border: 0;
  background: none;
  font-size: var(--text-sm);
  text-align: left;
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}

.link:hover {
  text-decoration-thickness: 2px;
}

/* At the end of the name of its row on a small screen, and under it on a larger one */
.about .link {
  min-height: var(--touch);
  margin-left: auto;
}

.head {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--space-4);
}

section {
  display: grid;
  gap: var(--space-2);
}

h3 {
  font-size: var(--text-md);
}

ul {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

li .link {
  font-size: inherit;
}

@media (width >= 64rem) {
  .about .link {
    justify-self: start;
    min-height: var(--space-8);
    margin: 0;
  }
}

@media (width >= 80rem) {
  .room {
    display: grid;
    grid-template-columns: minmax(0, 1fr) clamp(20rem, 22vw, 30rem);
    align-items: start;
    gap: var(--space-10);
  }

  aside {
    position: sticky;
    top: var(--space-6);
    display: grid;
    gap: var(--space-4);
    max-height: calc(100dvh - 2 * var(--space-6));
    padding: var(--space-6);
    overflow-y: auto;
    border-radius: var(--radius-md);
    background: var(--surface-raised);
    --surface-control: var(--surface-page);
  }
}
</style>
