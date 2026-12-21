<script setup lang="ts">
import { ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Project, type ProjectFile, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiForm from '@/components/UiForm.vue';

/** The colour of the filament an object is meant for. */
const props = defineProps<{ project: Project; file: ProjectFile; shown: string }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ changed: [file: ProjectFile] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();

/** Common filaments. They belong to the objects, not to the interface. */
const FILAMENTS = {
  white: '#e8e6e0',
  grey: '#8b9296',
  black: '#1d1f21',
  yellow: '#f0b010',
  orange: '#e8641b',
  red: '#b3202c',
  green: '#4f8a3a',
  blue: '#2f6f8f',
  brown: '#7a4a2b',
} as const;

const color = ref('');
watch(open, () => {
  error.value = undefined;
  color.value = props.shown;
});

async function save(chosen: string | null): Promise<void> {
  const path = { project_id: props.project.id, file_id: props.file.id };
  await run(async () => {
    const file = await unwrap(
      api.PUT('/api/v1/projects/{project_id}/files/{file_id}/color', {
        params: { path },
        body: { color: chosen },
      }),
    );
    open.value = false;
    emit('changed', file);
  });
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t('color.title')" :text="t('color.text')">
    <UiForm :submit="t('common.save')" :busy="busy" :error="error" @submit="save(color)">
      <fieldset>
        <legend class="visually-hidden">{{ t('color.title') }}</legend>
        <label v-for="(value, name) in FILAMENTS" :key="name">
          <input v-model="color" type="radio" name="filament" :value="value" />
          <span class="swatch" :style="{ background: value }" />
          <span>{{ t(`color.${name}`) }}</span>
        </label>
        <label>
          <input v-model="color" type="color" />
          <span>{{ t('color.other') }}</span>
        </label>
      </fieldset>
      <template v-if="file.color" #actions>
        <UiButton :busy="busy" @click="save(null)">{{ t('color.automatic') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
</template>

<style scoped>
fieldset {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(8rem, 1fr));
  gap: var(--space-1) var(--space-3);
  margin: 0;
  padding: 0;
  border: 0;
}

label {
  position: relative;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-height: var(--touch);
  cursor: pointer;
}

input[type='radio'] {
  position: absolute;
  opacity: 0;
}

.swatch,
input[type='color'] {
  flex: none;
  width: 2rem;
  height: 2rem;
  overflow: hidden;
  padding: 0;
  border: 1px solid var(--line-control);
  border-radius: 50%;
}

input[type='color']::-webkit-color-swatch-wrapper {
  padding: 0;
}

input:checked + .swatch {
  outline: 2px solid var(--text);
  outline-offset: 2px;
}

input:focus-visible + .swatch {
  outline-offset: 4px;
}

label:has(:checked) {
  font-weight: var(--weight-strong);
}
</style>
