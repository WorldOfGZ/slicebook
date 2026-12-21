<script setup lang="ts">
import UiStatus from './UiStatus.vue';

/** Something to know before going on. It stays: nothing important may disappear by itself. */
withDefaults(defineProps<{ kind?: 'neutral' | 'success' | 'warning' | 'danger' }>(), {
  kind: 'neutral',
});
</script>

<template>
  <div class="notice">
    <UiStatus :kind="kind"><slot /></UiStatus>
    <slot name="actions" />
  </div>
</template>

<style scoped>
.notice {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
  --surface-control: var(--surface-page);
}
</style>
