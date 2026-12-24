<script setup lang="ts">
/** A few numbers side by side, each with its name above and a word below. */
defineProps<{ figures: { name: string; value: string; about?: string; danger?: boolean }[]; tight?: boolean }>();
</script>

<template>
  <dl :class="{ tight }" :style="{ '--count': figures.length }">
    <div v-for="one in figures" :key="one.name" :class="{ danger: one.danger }">
      <dt>{{ one.name }}</dt>
      <dd>
        <strong>{{ one.value }}</strong>
        <span v-if="one.about" class="muted">{{ one.about }}</span>
      </dd>
    </div>
  </dl>
</template>

<style scoped>
dl {
  display: grid;
  grid-template-columns: repeat(var(--count), minmax(0, 1fr));
  gap: var(--space-4);
  margin: 0;
}

/* A name on two lines never pushes its number under the others. */
dl > div {
  display: grid;
  grid-row: span 2;
  grid-template-rows: subgrid;
  gap: 0;
}

dt {
  align-self: end;
}

dt,
.muted {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

dd {
  display: grid;
  align-content: start;
  margin: 0;
}

strong {
  font-size: var(--text-xl);
  font-weight: var(--weight-title);
  line-height: 1.2;
}

.danger strong {
  color: var(--danger);
}

@media (width < 40rem) {
  dl:not(.tight) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
