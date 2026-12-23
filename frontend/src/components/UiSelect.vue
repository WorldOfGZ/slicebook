<script setup lang="ts" generic="T extends string">
import { useId } from 'vue';

import UiIcon, { type IconName } from './UiIcon.vue';

/** With an icon, or bare next to a visible name, the label is only read aloud. */
defineProps<{
  label: string;
  options: readonly { value: T; label: string }[];
  hint?: string;
  icon?: IconName;
  bare?: boolean;
  /** The first option, without a value, is no answer. */
  required?: boolean;
}>();
const value = defineModel<T>({ required: true });
const id = useId();
</script>

<template>
  <div class="field select" :class="{ inline: icon }">
    <UiIcon v-if="icon" :name="icon" />
    <div class="label" :class="{ 'visually-hidden': icon || bare }">
      <label :for="id">{{ label }}</label>
      <slot name="help" />
    </div>
    <!-- The browser's own list: the best control on a phone, and accessible as is. -->
    <select :id="id" v-model="value" :required="required" :aria-describedby="hint && `${id}-hint`">
      <option v-for="option in options" :key="option.value" :value="option.value">
        {{ option.label }}
      </option>
    </select>
    <p v-if="hint" :id="`${id}-hint`" class="hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.select {
  display: grid;
  /* Next to others, it shares their lines (UiFieldGroups). */
  grid-row: var(--field-span, auto);
  grid-template-rows: var(--field-lines, none);
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-1);
}

.hint {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.label {
  display: flex;
  align-items: center;
  align-self: var(--field-label, auto);
  gap: var(--space-1);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

select {
  min-width: 0;
  min-height: var(--touch);
  text-overflow: ellipsis;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
}

/* The list, once open, which some browsers draw with the colours of the control. It covers what is
   below, often another field: neither the grey of a field, nor the one of a window. */
option {
  background: var(--surface-hover);
}

.inline {
  display: flex;
  align-items: center;
}

.inline select {
  padding-inline: var(--space-1);
  border: 0;
  background: none;
  cursor: pointer;
  field-sizing: content;
}

</style>
