<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';

/**
 * Says why sharing is greyed over plain HTTP. It is not refused: a home may have nothing else, and
 * still want to give a file to someone on the same network.
 */
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ proceed: [] }>();
const { t } = useI18n();

function proceed(): void {
  open.value = false;
  emit('proceed');
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t('shares.gate_title')" :text="t('shares.gate_text')">
    <ul>
      <li>{{ t('shares.gate_reach') }}</li>
      <li>{{ t('shares.gate_clear') }}</li>
    </ul>
    <p>{{ t('shares.gate_do') }}</p>
    <template #actions>
      <UiButton @click="proceed">{{ t('shares.gate_anyway') }}</UiButton>
      <UiButton variant="primary" @click="open = false">{{ t('common.understood') }}</UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
ul {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding-left: var(--space-6);
}
</style>
