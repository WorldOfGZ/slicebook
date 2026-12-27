<script setup lang="ts">
import { CheckboxIndicator, CheckboxRoot } from 'reka-ui';

import UiIcon from './UiIcon.vue';

/** One box of a list to tick, large enough for a thumb. Among several that are alike, it says which one it is. */
defineProps<{ label: string; number?: number; disabled?: boolean; id?: string }>();
const ticked = defineModel<boolean>({ required: true });
</script>

<template>
  <CheckboxRoot
    :id="id"
    :model-value="ticked"
    :disabled="disabled"
    :aria-label="label"
    class="tick"
    @update:model-value="ticked = $event === true"
  >
    <span v-if="!ticked && number" aria-hidden="true">{{ number }}</span>
    <CheckboxIndicator class="mark"><UiIcon name="check" /></CheckboxIndicator>
  </CheckboxRoot>
</template>

<style scoped>
.tick {
  position: relative;
  display: grid;
  flex: none;
  place-items: center;
  width: 2rem;
  height: 2rem;
  padding: 0;
  border: 1px solid var(--line-control);
  border-radius: calc(var(--radius-sm) / 2);
  background: none;
  color: var(--text-muted);
  font-size: var(--text-sm);
  font-variant-numeric: tabular-nums;
  cursor: pointer;
}

/* A finger needs more room than an eye. */
.tick::after {
  position: absolute;
  inset: calc((2rem - var(--touch)) / 2);
  content: '';
}

.tick:hover:not(:disabled) {
  background: var(--surface-hover);
}

.tick[data-state='checked'],
.tick[data-state='checked']:hover {
  border-color: var(--text);
  background: var(--text);
  color: var(--surface-page);
}

.tick:disabled {
  cursor: default;
}

.mark {
  display: grid;
  font-size: var(--text-md);
}

.mark .icon {
  stroke-width: 2.2;
}
</style>
