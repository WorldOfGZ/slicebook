<script setup lang="ts">
import { computed, nextTick, reactive, ref, useId } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Article, type Articles, type Project, unwrap } from '@/api/client';
import { finds, isSame, MOST } from '@/articles';
import ArticleCabinet from '@/components/ArticleCabinet.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiFind from '@/components/UiFind.vue';
import UiIcon from '@/components/UiIcon.vue';
import { useMeasures } from '@/i18n/format';
import ArticleDialog from '@/views/articles/ArticleDialog.vue';

/** What an object takes besides its printed parts, several in one go. It joins the page as it opens. */
const props = defineProps<{ project: Project }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const { each, money } = useMeasures();
const id = useId();

const list = ref<Articles>();
const reading = useAction();
const load = () =>
  reading.run(async () => {
    list.value = await unwrap(api.GET('/api/v1/articles'));
  });
void load();

const query = ref('');
const shown = computed(() => {
  const { articles = [], categories = [] } = list.value ?? {};
  return articles.filter((one) => finds(query.value, one, categories.find((other) => other.id === one.category_id)));
});
const isNew = computed(() => !!query.value.trim() && !list.value?.articles.some(({ name }) => isSame(name, query.value)));

/** What is there already, which is not touched here: what is chosen comes on top of it. */
const there = computed(() => new Map(props.project.hardware.map((one) => [one.article_id, one.quantity])));

/** How many of each one. */
const basket = reactive(new Map<string, number>());
const taken = computed(() => new Set(basket.keys()));
function take(article: Article, count: number): void {
  if (count > 0) basket.set(article.id, Math.min(MOST, count));
  else basket.delete(article.id);
}
/** One that is not chosen any more loses its number, and the keyboard goes on from the button that stays. */
async function less(article: Article): Promise<void> {
  const count = (basket.get(article.id) ?? 0) - 1;
  take(article, count);
  if (count > 0) return;
  await nextTick();
  document.getElementById(`${id}-${article.id}`)?.focus();
}
/** Once someone is done typing. A number that says nothing goes back to what it was. */
function type(article: Article, event: Event): void {
  const field = event.target as HTMLInputElement;
  const count = Math.floor(Number(field.value));
  if (field.value.trim() && count >= 0) take(article, count);
  field.value = String(basket.get(article.id) ?? 0);
}

const chosen = computed(() => (list.value?.articles ?? []).filter((one) => basket.has(one.id)));
const about = computed(() => {
  if (!chosen.value.length) return t('articles.basket_how');
  const { currency } = list.value ?? {};
  if (!currency) return '';
  const priced = chosen.value.filter((one) => one.each !== null);
  const sum = priced.reduce((total, one) => total + (one.each ?? 0) * (basket.get(one.id) ?? 0), 0);
  const unpriced = chosen.value.length - priced.length;
  // A few washers cost less than a cent.
  const written = sum < 0.1 ? each(sum, currency) : money(sum, currency);
  return [priced.length && t('articles.sum', { price: written }), unpriced && t('articles.sum_unpriced', { n: unpriced })]
    .filter(Boolean)
    .join(', ');
});

const describing = ref(false);
/** Without one, a new one is described. */
const edited = ref<Article>();
function describe(article?: Article): void {
  edited.value = article;
  describing.value = true;
}
/** One that was just described is there because the object takes it. One that was corrected stays as it was chosen. */
async function onSaved(article: Article): Promise<void> {
  await load();
  if (edited.value) {
    // The page under this window says its name and its price.
    if (there.value.has(article.id)) emit('changed');
    return;
  }
  take(article, (basket.get(article.id) ?? 0) + 1);
  query.value = '';
  await nextTick();
  document.getElementById(`${id}-${article.id}`)?.scrollIntoView({ block: 'center' });
}
async function onDeleted(): Promise<void> {
  if (edited.value) basket.delete(edited.value.id);
  await load();
}

const { busy, error, run } = useAction();
async function save(): Promise<void> {
  const body = [...basket].map(([article_id, quantity]) => ({ article_id, quantity }));
  const params = { path: { project_id: props.project.id } };
  if (!(await run(() => unwrap(api.POST('/api/v1/projects/{project_id}/articles', { params, body }))))) return;
  open.value = false;
  emit('changed');
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t('complete.add')" wide framed :kept="basket.size > 0">
    <UiFind v-model="query" :label="t('articles.find')" :hint="t('articles.find_hint')" />
    <div class="list">
      <p v-if="reading.error.value" class="error" role="alert">
        {{ t(`errors.${reading.error.value}`) }}
        <UiButton v-if="!list" :busy="reading.busy.value" @click="load">{{ t('common.retry') }}</UiButton>
      </p>
      <template v-if="list">
        <ArticleCabinet :articles="shown" :categories="list.categories" :currency="list.currency" :taken="taken" inside>
          <template #drawer="{ article }">
            <button
              type="button"
              class="link"
              :aria-label="t('common.action_on', { action: t('common.change'), subject: article.name })"
              @click="describe(article)"
            >
              {{ t('common.change') }}
            </button>
            <span v-if="there.has(article.id)" class="muted">{{ t('articles.in_project', { n: there.get(article.id) }) }}</span>
            <div class="stepper" :class="{ taken: basket.has(article.id) }">
              <template v-if="basket.has(article.id)">
                <button type="button" :aria-label="t('articles.less', { name: article.name })" @click="less(article)">
                  <UiIcon name="minus" />
                </button>
                <input
                  :value="basket.get(article.id)"
                  :aria-label="t('articles.many', { name: article.name })"
                  inputmode="numeric"
                  maxlength="4"
                  autocomplete="off"
                  @change="type(article, $event)"
                />
              </template>
              <button
                :id="`${id}-${article.id}`"
                key="more"
                type="button"
                class="more"
                :aria-label="t('articles.more', { name: article.name })"
                @click="take(article, (basket.get(article.id) ?? 0) + 1)"
              >
                <UiIcon name="plus" />
              </button>
            </div>
          </template>
        </ArticleCabinet>
        <p v-if="!list.articles.length" class="muted">{{ t('articles.empty_text') }}</p>
        <p class="muted" role="status">{{ shown.length || !list.articles.length ? '' : t('articles.none') }}</p>
        <div class="more-ways">
          <UiButton class="create" @click="describe()">
            {{ isNew ? t('articles.create', { name: query.trim() }) : t('articles.new') }}
          </UiButton>
          <!-- It leaves this window, and what was chosen in it. -->
          <RouterLink v-if="!basket.size" v-slot="{ href, navigate }" to="/projects/articles" custom>
            <UiButton :href="href" @click="navigate">{{ t('articles.manage') }}</UiButton>
          </RouterLink>
        </div>
      </template>
    </div>
    <div class="bar">
      <p role="status">
        <strong>{{ chosen.length ? t('articles.count', chosen.length) : t('articles.basket_empty') }}</strong>
        <span class="muted">{{ about }}</span>
      </p>
      <UiButton v-if="chosen.length" variant="primary" :busy="busy" @click="save">{{ t('articles.add_to_project') }}</UiButton>
      <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
    </div>
  </UiDialog>
  <ArticleDialog
    v-if="describing && list"
    v-model:open="describing"
    :article="edited"
    :name="isNew ? query.trim() : ''"
    :list="list"
    @saved="onSaved"
    @deleted="onDeleted"
  />
</template>

<style scoped>
/* From one edge of the window to the other, so that nothing is cut at its sides. */
.list,
.bar {
  margin-inline: calc(var(--space-4) * -1);
  padding-inline: var(--space-4);
}

.list {
  display: grid;
  align-content: start;
  gap: var(--space-4);
  min-height: 0;
  padding-block: 2px;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.more-ways {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.create {
  overflow-wrap: anywhere;
}

/* As the one of a category, in the list of all of them */
.link {
  align-self: start;
  min-height: var(--space-8);
  padding: 0;
  border: 0;
  background: none;
  font-size: var(--text-sm);
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}

.link:hover {
  text-decoration-thickness: 2px;
}

[role='status']:empty {
  margin-top: calc(var(--space-4) * -1);
}

.stepper {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  border-radius: var(--radius-pill);
  background: var(--surface-control);
}

.stepper.taken {
  grid-template-columns: minmax(1.75rem, var(--touch)) minmax(2rem, 1fr) minmax(1.75rem, var(--touch));
  background: var(--text);
  color: var(--surface-page);
}

.stepper button {
  display: grid;
  place-items: center;
  min-height: var(--touch);
  padding: 0;
  border: 0;
  border-radius: var(--radius-pill);
  background: none;
  cursor: pointer;
}

.stepper:not(.taken) button:hover {
  background: var(--surface-hover);
}

.stepper.taken button:hover {
  box-shadow: inset 0 0 0 2px var(--surface-page);
}

.stepper input {
  width: 100%;
  min-width: 0;
  padding: 0;
  border: 0;
  outline: none;
  background: none;
  font-weight: var(--weight-strong);
  font-variant-numeric: tabular-nums;
  text-align: center;
}

.stepper input:focus-visible {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

.stepper:has(input:focus-visible) {
  outline: var(--focus-ring);
  outline-offset: 2px;
}

.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2) var(--space-4);
  min-height: calc(var(--touch) + var(--space-4));
  /* The list goes on under it. */
  margin-top: calc(var(--space-4) * -1);
  padding-top: var(--space-4);
  border-top: 1px solid var(--line);
}

.bar p {
  display: grid;
}

.bar .error {
  flex-basis: 100%;
}

.muted {
  font-size: var(--text-sm);
}

.error {
  color: var(--danger);
  font-weight: var(--weight-strong);
}

strong {
  font-weight: var(--weight-strong);
}

@media (width >= 40rem) {
  .list,
  .bar {
    margin-inline: calc(var(--space-6) * -1);
    padding-inline: var(--space-6);
  }
}
</style>
