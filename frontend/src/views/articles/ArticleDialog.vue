<script setup lang="ts">
import { computed, nextTick, reactive, ref, useId, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Article, type Articles, type ArticleShape, unwrap } from '@/api/client';
import { isSame, needing } from '@/articles';
import ArticlePicture from '@/components/ArticlePicture.vue';
import ShapePicker from '@/components/ShapePicker.vue';
import ShapeTiles from '@/components/ShapeTiles.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import { guess, isSized, SAMPLES, SIZES } from '@/drawings';
import { useMeasures } from '@/i18n/format';
import { useSession } from '@/stores/session';

import { OTHER, useKinds } from './kinds';

/**
 * An article, for every project that takes it. It joins the page as it opens: it is then above what
 * asked for it, and starts from what is known by then.
 */
const props = defineProps<{
  article?: Article;
  /** Of a new one, when someone looked for it first. */
  name?: string;
  list: Articles;
}>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ saved: [article: Article]; deleted: [] }>();
const { t, locale } = useI18n();
const { each: write } = useMeasures();
const session = useSession();
const { busy, error, run } = useAction();
const id = useId();

const { article, list } = props;
const used = article ? needing(article) : 0;
const form = reactive({
  name: article?.name ?? props.name ?? '',
  size: '',
  detail: '',
  category: '',
  reference: article?.reference ?? '',
  link: article?.link ?? '',
  price: article?.price?.toString() ?? '',
  pack: String(article?.pack ?? 1),
});

/** What it is, chosen by its drawing: people do not all have the same word for it. */
const kinds = useKinds(() => list);
const kind = ref(article ? (article.category_id ?? OTHER) : '');
const chosen = computed(() => kinds.value.find(({ value }) => value === kind.value));
const tiles = computed(() => [...kinds.value, { value: OTHER, name: t('articles.other'), shape: 'box' as const, wide: true }]);
/** What is known already is one line, until someone wants another one. */
const choosing = ref(!article);

/** A size and a word make a name. It is written whole where there is no such word, or when they want another. */
const named = ref(!!form.name);
const whole = computed(() => named.value || kind.value === OTHER || (!!chosen.value && !chosen.value.word));
const compose = (size: string, detail = '') =>
  t('articles.composed', { word: chosen.value?.word ?? '', size, detail }).replace(/\s+/g, ' ').trim();
const composed = computed(() => compose(form.size, form.detail));
const naming = useTemplateRef<HTMLElement>('naming');
async function rename(): Promise<void> {
  form.name = composed.value;
  named.value = true;
  await nextTick();
  naming.value?.querySelector('input')?.focus();
}
const example = computed(() => {
  const shape = kind.value === OTHER ? 'box' : chosen.value?.shape;
  return shape && !isSized(shape) ? t(`articles.examples.${shape}`) : t('articles.name_hint');
});

/** Those that are not on the list yet, written as people here write a number. */
const point = computed(() => new Intl.NumberFormat(locale.value).format(1.5).charAt(1));
const local = (size: string) => size.replaceAll('.', point.value);
const sizes = computed(() =>
  ((chosen.value && SIZES[chosen.value.shape]) ?? []).map(local).filter((size) => !list.articles.some(({ name }) => isSame(name, compose(size)))),
);
const sample = computed(() => t('articles.size_hint', { size: local(SAMPLES[chosen.value?.shape ?? 'screw']) }));

/** A category in words of their own is made with the article. It has a drawing already, that can be changed. */
const isNew = computed(
  () => choosing.value && kind.value === OTHER && !!form.category.trim() && !kinds.value.some(({ name }) => isSame(name, form.category)),
);
const picked = ref<ArticleShape>();
const shape = computed({
  get: () => chosen.value?.shape ?? picked.value ?? guess(form.category, form.name),
  set: (value) => (picked.value = value),
});
const picking = ref(false);
watch(isNew, () => {
  picked.value = undefined;
  picking.value = false;
});

/** A field that is empty gives an empty text, and a number once something is typed in it. */
const price = computed(() => (String(form.price) === '' ? null : Number(form.price)));
const each = computed(() => {
  const pack = Number(form.pack);
  return price.value !== null && list.currency && pack > 0 ? write(price.value / pack, list.currency) : '';
});

/** Folded, unless there is something in it. An address that is refused is never out of sight. */
const buying = ref(!!(form.reference || form.link));
function unfold({ currentTarget }: Event): void {
  const fold = currentTarget as HTMLDetailsElement;
  fold.open = buying.value = true;
  // Safari only goes to a field that has its place on the page already.
  fold.getBoundingClientRect();
}

async function save(): Promise<void> {
  const { reference, link, pack } = form;
  const name = whole.value ? form.name : composed.value;
  const category = chosen.value?.name ?? form.category;
  const body = { name, category, shape: shape.value, reference, link, price: price.value, pack: Number(pack) };
  let saved: Article | undefined;
  const done = await run(async () => {
    saved = article
      ? await unwrap(api.PUT('/api/v1/articles/{article_id}', { params: { path: { article_id: article.id } }, body }))
      : await unwrap(api.POST('/api/v1/articles', { body }));
  });
  if (!done || !saved) return;
  open.value = false;
  emit('saved', saved);
}

const removing = ref(false);
function askToRemove(): void {
  // The projects that need it say no before the server does.
  error.value = used ? 'article_used' : undefined;
  removing.value = !used;
}
async function remove(article: Article): Promise<void> {
  const params = { path: { article_id: article.id } };
  if (!(await run(() => unwrap(api.DELETE('/api/v1/articles/{article_id}', { params }))))) return;
  removing.value = open.value = false;
  emit('deleted');
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t(article ? 'articles.edit' : 'articles.new')">
    <UiForm :submit="t('common.save')" :busy="busy" :error="removing ? undefined : error" @submit="save">
      <ShapeTiles v-if="choosing" v-model="kind" :legend="t('articles.kind')" :tiles="tiles" required />
      <div v-else class="made">
        <ArticlePicture :shape="chosen?.shape ?? 'box'" :name="form.name" />
        <p>
          <span class="muted">{{ t('articles.category') }}</span>
          <strong>{{ chosen?.name ?? t('articles.no_category') }}</strong>
        </p>
        <UiButton :aria-label="t('common.action_on', { action: t('common.change'), subject: t('articles.category') })" @click="choosing = true">
          {{ t('common.change') }}
        </UiButton>
      </div>

      <div v-if="whole" ref="naming" class="pair" :class="{ single: !choosing || kind !== OTHER }">
        <UiField v-model="form.name" :label="t('articles.name')" :hint="example" maxlength="120" required autocomplete="off" />
        <UiField
          v-if="choosing && kind === OTHER"
          v-model="form.category"
          :label="t('articles.own_category')"
          :hint="t('articles.own_category_hint')"
          maxlength="60"
          autocomplete="off"
        />
      </div>
      <div v-else class="sized">
        <div class="pair">
          <UiField
            v-model="form.size"
            :label="t('articles.size')"
            :hint="sample"
            :list="`${id}-sizes`"
            maxlength="40"
            :required="!form.detail.trim()"
            autocomplete="off"
          />
          <UiField v-model="form.detail" :label="t('articles.detail')" maxlength="60" autocomplete="off" />
          <datalist :id="`${id}-sizes`">
            <option v-for="size in sizes" :key="size" :value="size" />
          </datalist>
        </div>
        <p class="muted" aria-live="polite">
          <template v-if="form.size.trim() || form.detail.trim()">
            {{ t('articles.called') }} <strong>{{ composed }}</strong>
            <button
              type="button"
              class="link"
              :aria-label="t('common.action_on', { action: t('common.change'), subject: t('articles.name') })"
              @click="rename"
            >
              {{ t('common.change') }}
            </button>
          </template>
        </p>
      </div>

      <div v-if="isNew" class="new">
        <div class="made">
          <ArticlePicture :shape="shape" :name="form.name" />
          <p>
            <strong>{{ t('articles.new_category') }}</strong>
            <span class="muted">{{ t('articles.drawn_as', { shape: t(`articles.shapes.${shape}`) }) }}</span>
          </p>
          <UiButton :aria-expanded="picking" @click="picking = !picking">
            {{ t(picking ? 'articles.keep_shape' : 'articles.change_shape') }}
          </UiButton>
        </div>
        <ShapePicker v-if="picking" v-model="shape" />
      </div>

      <div v-if="list.currency" class="cost">
        <div class="pair">
          <UiField
            v-model="form.price"
            :label="t('articles.paid', { currency: list.currency })"
            type="number"
            inputmode="decimal"
            min="0"
            max="100000"
            step="any"
          />
          <UiField v-model="form.pack" :label="t('articles.pack')" type="number" inputmode="numeric" min="1" max="100000" required />
        </div>
        <p aria-live="polite">
          <strong v-if="each">{{ t('complete.each', { price: each }) }}</strong>
          <span v-else class="muted">{{ t('complete.price_hint') }}</span>
        </p>
        <p v-if="used" class="muted">{{ t('articles.follows', used) }}</p>
      </div>

      <details :open="buying" @toggle="buying = ($event.target as HTMLDetailsElement).open" @invalid.capture="unfold">
        <summary>
          <span>{{ t('articles.where') }}</span>
          <span class="muted">{{ t('articles.where_hint') }}</span>
        </summary>
        <div class="fields">
          <UiField v-model="form.reference" :label="t('articles.reference')" maxlength="80" autocomplete="off" />
          <UiField
            v-model="form.link"
            :label="t('articles.link')"
            :hint="t('links.url_hint')"
            type="url"
            pattern="https?://.+"
            maxlength="2000"
            autocomplete="off"
          />
        </div>
      </details>
      <p v-if="!session.alone" class="muted">{{ t('articles.everyone') }}</p>
      <template v-if="article" #actions>
        <UiButton :variant="used ? 'muted' : 'danger-quiet'" :busy="busy" @click="askToRemove">{{ t('common.delete') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
  <UiConfirm
    v-if="article"
    v-model:open="removing"
    :title="t('articles.delete_title', { name: article.name })"
    :text="t('articles.delete_text')"
    :action="t('common.delete')"
    :busy="busy"
    :error="error"
    @confirm="remove(article)"
  />
</template>

<style scoped>
/* As in UiFieldGroups: a hint under one of them never makes stairs. */
.pair {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: start;
  gap: var(--space-3);
}

.single {
  grid-template-columns: minmax(0, 1fr);
}

.sized,
.cost {
  display: grid;
  gap: var(--space-1);
}

/* The line of the name keeps its room, so that nothing moves once something is typed. */
.sized > p {
  min-height: 1lh;
  overflow-wrap: anywhere;
}

.sized strong {
  color: var(--text);
}

.link {
  margin-left: var(--space-1);
  padding: 0;
  border: 0;
  background: none;
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}

.link:hover {
  text-decoration-thickness: 2px;
}

.new {
  display: grid;
  gap: var(--space-3);
  padding: var(--space-4);
  border-radius: var(--radius-sm);
  background: var(--surface-hover);
}

.made {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2) var(--space-4);
}

.made .article {
  flex: none;
  width: 4rem;
}

.made p {
  display: grid;
  flex: 1 1 8rem;
}

summary {
  padding-block: var(--space-2);
  font-weight: var(--weight-strong);
  cursor: pointer;
}

summary .muted {
  margin-left: var(--space-2);
  font-weight: normal;
}

.fields {
  display: grid;
  gap: var(--space-4);
  padding-top: var(--space-2);
}

.muted {
  font-size: var(--text-sm);
}

strong {
  font-weight: var(--weight-strong);
}
</style>
