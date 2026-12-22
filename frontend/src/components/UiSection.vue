<script setup lang="ts">
import { useId } from 'vue';

/** A subject inside a page: its name, what to know about it, and its controls. */
defineProps<{
  title: string;
  text?: string;
  /** The content is a list of UiSetting. */
  rows?: boolean;
}>();
const id = useId();
</script>

<template>
  <section :aria-labelledby="id">
    <header>
      <h2 :id="id">{{ title }}</h2>
      <!-- The main action of the section -->
      <slot name="action" />
    </header>
    <p v-if="text">{{ text }}</p>
    <div v-if="rows" class="rows"><slot /></div>
    <slot v-else />
  </section>
</template>

<style scoped>
section {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-4);
}

header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2) var(--space-4);
}

section > p {
  max-width: 34rem;
  margin-top: calc(var(--space-3) * -1);
  color: var(--text-muted);
}

.rows {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(36rem, 100%), 1fr));
  column-gap: var(--space-12);
  border-bottom: 1px solid var(--line);
}
</style>
