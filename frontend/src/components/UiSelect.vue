<script setup lang="ts" generic="T extends string">
import { computed, useId } from 'vue';

import UiIcon, { type IconName } from './UiIcon.vue';

interface Option {
  value: T;
  label: string;
  /** Those that follow each other with the same one are under its name. */
  group?: string;
}
/** With an icon, inline, or bare next to a visible name, the label is only read aloud. */
const props = defineProps<{
  label: string;
  options: readonly Option[];
  hint?: string;
  icon?: IconName;
  bare?: boolean;
  /** Among words that are read, with nothing around it. An icon does it too. */
  inline?: boolean;
  /** The first option, without a value, is no answer. */
  required?: boolean;
}>();
const value = defineModel<T>({ required: true });
const id = useId();
const groups = computed(() => [...Map.groupBy(props.options, ({ group }) => group)]);
</script>

<template>
  <div class="field select" :class="{ inline: icon || inline }">
    <UiIcon v-if="icon" :name="icon" />
    <div class="label" :class="{ 'visually-hidden': icon || inline || bare }">
      <label :for="id">{{ label }}</label>
      <slot name="help" />
    </div>
    <!-- The browser's own list: the best control on a phone, and accessible as is. -->
    <select :id="id" v-model="value" :required="required" :aria-describedby="hint && `${id}-hint`">
      <template v-for="[name, own] in groups" :key="name">
        <optgroup v-if="name" :label="name">
          <option v-for="option in own" :key="option.value" :value="option.value">{{ option.label }}</option>
        </optgroup>
        <template v-else>
          <option v-for="option in own" :key="option.value" :value="option.value">{{ option.label }}</option>
        </template>
      </template>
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
option,
optgroup {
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
