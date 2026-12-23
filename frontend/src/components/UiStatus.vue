<script setup lang="ts">
withDefaults(defineProps<{ kind?: 'neutral' | 'success' | 'warning' | 'danger' }>(), {
  kind: 'neutral',
});
</script>

<template>
  <!-- The text carries the meaning; the colour only repeats it. -->
  <span class="status" :class="kind"><slot /></span>
</template>

<style scoped>
.status {
  display: inline-flex;
  align-items: flex-start;
  gap: var(--space-2);
  color: var(--text-muted);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.status::before {
  flex: none;
  width: 0.625rem;
  height: 0.625rem;
  /* In the middle of the first line, however many there are. */
  margin-top: calc((1lh - 0.625rem) / 2);
  border-radius: 2px;
  background: currentColor;
  content: '';
}

.success {
  color: var(--success);
}

.warning {
  color: var(--warning);
}

.danger {
  color: var(--danger);
}
</style>
