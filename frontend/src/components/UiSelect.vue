<script setup lang="ts" generic="T extends string">
import { useId } from 'vue';

defineProps<{ label: string; options: readonly { value: T; label: string }[] }>();
const value = defineModel<T>({ required: true });
const id = useId();
</script>

<template>
  <div class="select">
    <div class="label">
      <label :for="id">{{ label }}</label>
      <slot name="help" />
    </div>
    <!-- The browser's own list: the best control on a phone, and accessible as is. -->
    <select :id="id" v-model="value">
      <option v-for="option in options" :key="option.value" :value="option.value">
        {{ option.label }}
      </option>
    </select>
  </div>
</template>

<style scoped>
.select {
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

select {
  min-height: var(--touch);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
}
</style>
