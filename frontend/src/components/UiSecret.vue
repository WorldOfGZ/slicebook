<script setup lang="ts">
import { ref, useId, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { copyField } from '@/browser';

import UiButton from './UiButton.vue';

/** A text to copy: a link, a token, codes. It can still be selected if copying is refused. */
const props = defineProps<{
  label: string;
  value: string;
  lines?: number;
  /** On one line where there is room. */
  inline?: boolean;
}>();
const { t } = useI18n();
const id = useId();
const field = useTemplateRef<HTMLTextAreaElement>('field');
const copied = ref(false);

watch(
  () => props.value,
  () => (copied.value = false),
);

async function copy(): Promise<void> {
  if (field.value) copied.value = await copyField(field.value);
}
</script>

<template>
  <div class="secret" :class="{ inline }">
    <label :for="id">{{ label }}</label>
    <textarea :id="id" ref="field" :value="value" :rows="lines ?? 2" readonly spellcheck="false" />
    <div class="action">
      <UiButton @click="copy">{{ t('common.copy') }}</UiButton>
      <span role="status">{{ copied ? t('common.copied') : '' }}</span>
    </div>
  </div>
</template>

<style scoped>
.secret {
  display: grid;
  gap: var(--space-2);
  max-width: 34rem;
}

label {
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

textarea {
  width: 100%;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  resize: none;
  overflow-wrap: anywhere;
}

.action {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  font-size: var(--text-sm);
}

@media (width >= 40rem) {
  .inline {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .inline label {
    grid-column: 1 / -1;
  }

  .inline textarea {
    height: var(--touch);
  }
}
</style>
