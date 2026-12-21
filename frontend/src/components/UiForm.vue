<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { ErrorCode } from '@/api/client';

import UiButton from './UiButton.vue';

/** A form with its main button, and the reason of a failure next to it. */
withDefaults(
  defineProps<{
    submit: string;
    busy?: boolean;
    error?: ErrorCode;
    variant?: 'primary' | 'secondary' | 'danger';
  }>(),
  { variant: 'primary', error: undefined },
);
const emit = defineEmits<{ submit: [] }>();
const { t } = useI18n();
</script>

<template>
  <form @submit.prevent="busy || emit('submit')">
    <slot />
    <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
    <div class="actions">
      <UiButton type="submit" :variant="variant" :busy="busy">{{ submit }}</UiButton>
      <slot name="actions" />
    </div>
  </form>
</template>

<style scoped>
form {
  display: grid;
  gap: var(--space-4);
  max-width: 24rem;
}

.error {
  color: var(--danger);
  font-weight: var(--weight-strong);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
