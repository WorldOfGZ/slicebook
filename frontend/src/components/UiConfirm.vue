<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { ErrorCode } from '@/api/client';

import UiButton from './UiButton.vue';
import UiDialog from './UiDialog.vue';

/** Asks before something that cannot be undone. The text says what is lost. */
defineProps<{
  title: string;
  text: string;
  action: string;
  /** What the other button says, where "Cancel" could mean both. */
  stay?: string;
  busy?: boolean;
  error?: ErrorCode;
}>();
const open = defineModel<boolean>('open', { default: false });
const emit = defineEmits<{ confirm: [] }>();
const { t } = useI18n();
</script>

<template>
  <UiDialog v-model:open="open" :title="title" :text="text">
    <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
    <template #actions>
      <UiButton @click="open = false">{{ stay ?? t('common.cancel') }}</UiButton>
      <UiButton variant="danger" :busy="busy" @click="emit('confirm')">{{ action }}</UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
.error {
  color: var(--danger);
  font-weight: var(--weight-strong);
}
</style>
