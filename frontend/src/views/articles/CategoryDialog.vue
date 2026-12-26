<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type ArticleCategory, unwrap } from '@/api/client';
import ShapePicker from '@/components/ShapePicker.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';

/** The name of a category and its drawing, for all its articles. It joins the page as it opens. */
const props = defineProps<{ category: ArticleCategory; count: number }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();

const name = ref(props.category.name);
const shape = ref(props.category.shape);
const removing = ref(false);

const CATEGORY = '/api/v1/articles/categories/{category_id}';
const params = { path: { category_id: props.category.id } };
async function change(work: () => Promise<unknown>): Promise<void> {
  if (!(await run(work))) return;
  removing.value = open.value = false;
  emit('changed');
}
const save = () => change(() => unwrap(api.PUT(CATEGORY, { params, body: { name: name.value, shape: shape.value } })));
const remove = () => change(() => unwrap(api.DELETE(CATEGORY, { params })));
function askToRemove(): void {
  error.value = undefined;
  removing.value = true;
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t('articles.edit_category')">
    <UiForm :submit="t('common.save')" :busy="busy" :error="removing ? undefined : error" @submit="save">
      <UiField v-model="name" :label="t('articles.name')" maxlength="60" required autocomplete="off" />
      <div class="shape">
        <ShapePicker v-model="shape" />
        <p class="muted">{{ t('articles.shape_hint') }}</p>
      </div>
      <template #actions>
        <UiButton variant="danger-quiet" :busy="busy" @click="askToRemove">{{ t('articles.delete_category') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
  <UiConfirm
    v-model:open="removing"
    :title="t('articles.delete_category_title', { name: category.name })"
    :text="t('articles.delete_category_text', count)"
    :action="t('common.delete')"
    :busy="busy"
    :error="error"
    @confirm="remove"
  />
</template>

<style scoped>
.shape {
  display: grid;
  gap: var(--space-2);
}

.muted {
  font-size: var(--text-sm);
}
</style>
