<script setup lang="ts">
/** What the numbers that are being typed amount to. */
defineProps<{
  about?: string;
  lines: readonly { name: string; amount: string }[];
  /** The last line is what the others add up to. */
  total?: boolean;
}>();
</script>

<template>
  <div class="sums" :class="{ total }">
    <p v-if="about">{{ about }}</p>
    <dl>
      <div v-for="{ name, amount } in lines" :key="name">
        <dt>{{ name }}</dt>
        <dd>{{ amount }}</dd>
      </div>
    </dl>
    <slot />
  </div>
</template>

<style scoped>
.sums,
dl {
  display: grid;
  gap: var(--space-1);
  margin: 0;
}

.sums {
  align-self: start;
  padding: var(--space-4);
  border-radius: var(--radius-sm);
  background: var(--surface-page);
}

p,
.sums :slotted(p) {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

dl > div {
  display: flex;
  justify-content: space-between;
  gap: var(--space-4);
}

dd {
  margin: 0;
}

dd,
.total dl > div:last-child {
  font-weight: var(--weight-strong);
}
</style>
