<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { ErrorCode } from '@/api/client';

import UiButton from './UiButton.vue';
import UiStatus from './UiStatus.vue';

/**
 * A setting on one line: its name, its value and what can be done about it. A form does not go
 * here: it opens in a window. Goes inside a UiSection with `rows`.
 */
defineProps<{
  name: string;
  /** The text of the button, short because the name is next to it. */
  action?: string;
  danger?: boolean;
  busy?: boolean;
  /** What was just done, in place of the value. */
  done?: string;
  error?: ErrorCode;
}>();
const emit = defineEmits<{ act: [] }>();
const { t } = useI18n();
</script>

<template>
  <div class="setting">
    <div class="text">
      <div class="name">
        <h3>{{ name }}</h3>
        <slot name="help" />
      </div>
      <!-- Read aloud when it changes. -->
      <div class="value" role="status">
        <UiStatus v-if="done" kind="success">{{ done }}</UiStatus>
        <slot v-else />
      </div>
      <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
    </div>
    <div class="actions">
      <slot name="actions" />
      <UiButton
        v-if="action"
        :variant="danger ? 'danger-quiet' : 'secondary'"
        :busy="busy"
        :aria-label="t('common.action_on', { action, subject: name })"
        @click="emit('act')"
      >
        {{ action }}
      </UiButton>
    </div>
  </div>
</template>

<style scoped>
.setting {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2) var(--space-4);
  padding-block: var(--space-3);
  border-top: 1px solid var(--line);
}

.text {
  flex: 1 1 8rem;
  min-width: 0;
}

/* Several actions go under the text on a phone, rather than squeeze it. */
.setting:has(.actions > * + *) .text {
  flex-basis: 16rem;
}

.name {
  display: flex;
  align-items: center;
  gap: var(--space-1);
}

h3 {
  font-size: var(--text-md);
  font-weight: var(--weight-strong);
}

.value {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.error {
  color: var(--danger);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.actions {
  --button-side: var(--space-4);

  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
