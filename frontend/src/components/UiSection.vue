<script setup lang="ts">
import { useId } from 'vue';

/** A subject inside a page: its name, what to know about it, and its controls. */
defineProps<{ title: string; text?: string }>();
const id = useId();
</script>

<template>
  <section :aria-labelledby="id">
    <h2 :id="id">{{ title }}</h2>
    <p v-if="text">{{ text }}</p>
    <slot />
  </section>
</template>

<style scoped>
section {
  display: grid;
  gap: var(--space-4);
}

section > p {
  max-width: 34rem;
  margin-top: calc(var(--space-3) * -1);
  color: var(--text-muted);
}
</style>
