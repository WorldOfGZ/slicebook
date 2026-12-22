<script setup lang="ts">
import { SwitchRoot, SwitchThumb } from 'reka-ui';
import { useId } from 'vue';

defineProps<{
  label: string;
  /** What it switches, read aloud in place of a label that says "On" or "Off": the state does. */
  subject?: string;
  disabled?: boolean;
}>();
const checked = defineModel<boolean>({ default: false });
const id = useId();
</script>

<template>
  <div class="switch">
    <SwitchRoot :id="id" v-model="checked" :aria-label="subject ?? label" :disabled="disabled" class="track">
      <SwitchThumb class="thumb" />
    </SwitchRoot>
    <label :for="id" :aria-hidden="!!subject || undefined">{{ label }}</label>
  </div>
</template>

<style scoped>
.switch {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: var(--touch);
}

.track {
  flex: none;
  width: 2.75rem;
  height: 1.5rem;
  padding: 0 0.1875rem;
  border: 1px solid var(--line-control);
  border-radius: var(--radius-pill);
  background: var(--surface-control);
  cursor: pointer;
}

.track[data-state='checked'] {
  background: var(--action);
}

.track[data-disabled] {
  opacity: 0.55;
  cursor: not-allowed;
}

.thumb {
  display: block;
  width: 1rem;
  height: 1rem;
  border-radius: 50%;
  background: var(--line-control);
  transition: transform var(--duration);
}

.thumb[data-state='checked'] {
  background: var(--on-action);
  transform: translateX(1.25rem);
}
</style>
