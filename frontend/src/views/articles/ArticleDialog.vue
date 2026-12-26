<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Article, type ArticleCategory, type ArticleShape, unwrap } from '@/api/client';
import { isSame, needing } from '@/articles';
import ArticlePicture from '@/components/ArticlePicture.vue';
import ShapePicker from '@/components/ShapePicker.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import { guess } from '@/drawings';
import { useMeasures } from '@/i18n/format';
import { useSession } from '@/stores/session';

import CategoryField from './CategoryField.vue';

/**
 * An article, for every project that takes it. It joins the page as it opens: it is then above what
 * asked for it, and starts from what is known by then.
 */
const props = defineProps<{
  article?: Article;
  /** Of a new one, when someone looked for it first. */
  name?: string;
  categories: ArticleCategory[];
  /** Without it, nobody asks for a price. */
  currency?: string | null;
}>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ saved: [article: Article]; deleted: [] }>();
const { t } = useI18n();
const { each: write } = useMeasures();
const session = useSession();
const { busy, error, run } = useAction();

const categoryOf = (id?: string | null) => props.categories.find((one) => one.id === id)?.name ?? '';
const form = reactive({
  name: props.article?.name ?? props.name ?? '',
  category: categoryOf(props.article?.category_id),
  reference: props.article?.reference ?? '',
  link: props.article?.link ?? '',
  price: props.article?.price?.toString() ?? '',
  pack: String(props.article?.pack ?? 1),
});
const used = props.article ? needing(props.article) : 0;

/** A category that nobody wrote yet is made with the article. It has a drawing already, that can be changed. */
const known = computed(() => props.categories.find(({ name }) => isSame(name, form.category)));
const isNew = computed(() => !!form.category.trim() && !known.value);
const picked = ref<ArticleShape>();
const shape = computed({
  get: () => picked.value ?? guess(form.category, form.name),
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
  return price.value !== null && props.currency && pack > 0 ? write(price.value / pack, props.currency) : '';
});

async function save(): Promise<void> {
  const { name, category, reference, link, pack } = form;
  const body = { name, category, shape: shape.value, reference, link, price: price.value, pack: Number(pack) };
  let saved: Article | undefined;
  const done = await run(async () => {
    saved = props.article
      ? await unwrap(api.PUT('/api/v1/articles/{article_id}', { params: { path: { article_id: props.article.id } }, body }))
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
      <UiField v-model="form.name" :label="t('articles.name')" :hint="t('articles.name_hint')" maxlength="120" required autocomplete="off" />
      <div class="pair">
        <CategoryField v-model="form.category" :categories="categories" />
        <UiField v-model="form.reference" :label="t('articles.reference')" maxlength="80" autocomplete="off" />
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
      <UiField
        v-model="form.link"
        :label="t('articles.link')"
        :hint="t('links.url_hint')"
        type="url"
        pattern="https?://.+"
        maxlength="2000"
        autocomplete="off"
      />
      <template v-if="currency">
        <div class="pair">
          <UiField
            v-model="form.price"
            :label="t('articles.paid', { currency })"
            :hint="t('complete.price_hint')"
            type="number"
            inputmode="decimal"
            min="0"
            max="100000"
            step="any"
          />
          <UiField v-model="form.pack" :label="t('articles.pack')" type="number" inputmode="numeric" min="1" max="100000" required />
        </div>
        <p class="each" aria-live="polite">
          <strong v-if="each">{{ t('complete.each', { price: each }) }}</strong>
          <span v-if="used" class="muted">{{ t('articles.follows', used) }}</span>
        </p>
      </template>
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
  width: 5.5rem;
}

.made p {
  display: grid;
  flex: 1 1 8rem;
}

.each {
  display: grid;
}

.muted {
  font-size: var(--text-sm);
}

strong {
  font-weight: var(--weight-strong);
}

.each:empty {
  display: none;
}
</style>
