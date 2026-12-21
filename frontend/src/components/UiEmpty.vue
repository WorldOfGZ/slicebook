<script setup lang="ts">
/** An empty list. The text says what to do next, and the slot holds the action. */
defineProps<{ title: string; text: string }>();
</script>

<template>
  <div class="empty">
    <h2>{{ title }}</h2>
    <p>{{ text }}</p>
    <div v-if="$slots.default" class="actions"><slot /></div>
  </div>
</template>

<style scoped>
.empty {
  display: grid;
  justify-items: start;
  gap: var(--space-2);
  padding: var(--space-6);
  border-radius: var(--radius-md);
  background: var(--surface-raised);
  --surface-control: var(--surface-page);
}

.empty p {
  max-width: 34rem;
  color: var(--text-muted);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2) var(--space-4);
  margin-top: var(--space-2);
}
</style>
