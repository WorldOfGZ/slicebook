<script setup lang="ts" generic="T extends { id: string }">
/** A list of things with a few words and actions each. One column on a phone. */
defineProps<{ rows: readonly T[]; empty: string }>();
</script>

<template>
  <p v-if="!rows.length" class="muted">{{ empty }}</p>
  <ul v-else>
    <li v-for="row in rows" :key="row.id" :class="{ pictured: $slots.picture }">
      <slot name="picture" :row="row" />
      <div class="text"><slot :row="row" /></div>
      <div v-if="$slots.actions" class="actions"><slot name="actions" :row="row" /></div>
    </li>
  </ul>
</template>

<style scoped>
ul {
  display: grid;
  /* As many columns as there is room for */
  grid-template-columns: repeat(auto-fill, minmax(min(36rem, 100%), 1fr));
  column-gap: var(--space-12);
  margin: 0;
  padding: 0;
  border-bottom: 1px solid var(--line);
  list-style: none;
}

li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2) var(--space-4);
  padding-block: var(--space-3);
  border-top: 1px solid var(--line);
}

.pictured {
  display: grid;
  grid-template-columns: 4.5rem minmax(0, 1fr) auto;
}

/* Rows that stand side by side start at the same height, however long they are. */
.pictured > :not(.actions) {
  align-self: start;
}

.text {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  flex: 1 1 14rem;
  gap: var(--space-1);
  min-width: 0;
}

.text :slotted(.muted) {
  font-size: var(--text-sm);
}

.actions {
  --button-side: var(--space-4);

  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

@media (width < 40rem) {
  .pictured {
    grid-template-columns: 4.5rem minmax(0, 1fr);
  }

  .pictured .actions {
    grid-column: 2;
  }
}
</style>
