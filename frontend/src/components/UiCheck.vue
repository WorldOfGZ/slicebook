<script setup lang="ts">
import { CheckboxIndicator, CheckboxRoot } from 'reka-ui';
import { useId } from 'vue';

import UiIcon from './UiIcon.vue';

/**
 * Something that is so or not, with what it means under it. A switch turns something on instead. The slot
 * is for a label in several parts: --check-indent then puts the hint under one of them.
 */
defineProps<{ label: string; hint?: string; disabled?: boolean }>();
const checked = defineModel<boolean>({ default: false });
const id = useId();
</script>

<template>
  <div class="check">
    <CheckboxRoot
      :id="id"
      :model-value="checked"
      :disabled="disabled"
      :aria-describedby="hint && `${id}-hint`"
      class="box"
      @update:model-value="checked = $event === true"
    >
      <CheckboxIndicator class="mark"><UiIcon name="check" /></CheckboxIndicator>
    </CheckboxRoot>
    <label :for="id"><slot>{{ label }}</slot></label>
    <p v-if="hint" :id="`${id}-hint`" class="muted">{{ hint }}</p>
  </div>
</template>

<style scoped>
/* The box goes with the first line of its label, whatever comes under it. */
.check {
  display: grid;
  grid-template-columns: 1.5rem minmax(0, 1fr);
  align-items: start;
  gap: 0 var(--space-3);
}

.box {
  position: relative;
  display: grid;
  place-items: center;
  width: 1.5rem;
  height: 1.5rem;
  padding: 0;
  border: 1px solid var(--line-control);
  border-radius: calc(var(--radius-sm) / 2);
  background: var(--surface-control);
  cursor: pointer;
}

/* A finger needs more room than an eye. */
.box::after {
  position: absolute;
  inset: calc((1.5rem - var(--touch)) / 2);
  content: '';
}

.box[data-state='checked'] {
  border-color: var(--text);
  background: var(--text);
  color: var(--surface-page);
}

.mark {
  display: grid;
}

label {
  font-weight: var(--weight-strong);
  overflow-wrap: anywhere;
  cursor: pointer;
}

.muted {
  grid-column: 2;
  padding-left: var(--check-indent, 0);
  font-size: var(--text-sm);
}
</style>
