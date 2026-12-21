<script setup lang="ts">
import { computed, useId } from 'vue';

defineOptions({ inheritAttrs: false });
const props = defineProps<{ label: string; hint?: string; error?: string }>();
const value = defineModel<string>({ default: '' });

const id = useId();
const describedBy = computed(
  () =>
    [props.error && `${id}-error`, props.hint && `${id}-hint`].filter(Boolean).join(' ') ||
    undefined,
);
</script>

<template>
  <div class="field">
    <div class="label">
      <label :for="id">{{ label }}</label>
      <slot name="help" />
    </div>
    <input
      :id="id"
      v-model="value"
      v-bind="$attrs"
      :aria-invalid="error ? true : undefined"
      :aria-describedby="describedBy"
    />
    <p v-if="error" :id="`${id}-error`" class="error">{{ error }}</p>
    <p v-if="hint" :id="`${id}-hint`" class="hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.field {
  display: grid;
  gap: var(--space-1);
}

.label {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

input {
  width: 100%;
  min-height: var(--touch);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
}

input[aria-invalid] {
  border-color: var(--danger);
}

.hint,
.error {
  font-size: var(--text-sm);
}

.hint {
  color: var(--text-muted);
}

.error {
  color: var(--danger);
}
</style>
