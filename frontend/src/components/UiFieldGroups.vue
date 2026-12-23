<script setup lang="ts">
import { computed } from 'vue';

/**
 * Fields in groups, side by side when there is room: the window has to be a wide one. There is one
 * slot for each group. A single group is a plain form, in one column.
 */
interface Group {
  name: string;
  title?: string;
  /** Takes two of the three columns. */
  double?: boolean;
  /** Comes after the others, on all the columns. */
  whole?: boolean;
}
const props = defineProps<{ groups: readonly Group[] }>();

const placed = computed(() => {
  let column = 1;
  return props.groups.map((group) => {
    const start = column;
    if (!group.whole) column += group.double ? 2 : 1;
    return { ...group, start };
  });
});
</script>

<template>
  <div class="groups" :class="{ several: groups.length > 1 }">
    <div
      v-for="{ name, title, double, whole, start } in placed"
      :key="name"
      class="group"
      :class="{ double, whole }"
      :style="{ '--start': start }"
      :role="title && 'group'"
      :aria-label="title"
    >
      <h3 v-if="title">{{ title }}</h3>
      <slot :name="name" />
    </div>
  </div>
</template>

<style scoped>
.groups,
.group {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-4);
}

.several {
  row-gap: var(--space-6);
}

/* Side by side, fields share their lines: labels, then what is typed, then hints. A label that
   needs two lines, or a longer hint, moves its neighbours as well, and never makes stairs. */
@media (width >= 40rem) {
  .several .group {
    --field-span: span 3;
    --field-lines: subgrid;
    --field-label: end;

    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .several h3,
  .several :deep(.sums) {
    grid-column: 1 / -1;
  }
}

/* With room for three, a double group takes two columns and the other one the third. They share
   the same lines too. */
@media (width >= 60rem) {
  .several {
    /* Dense: each group starts at the top again. */
    grid-auto-flow: row dense;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: var(--space-4) var(--space-6);
  }

  .several .group {
    display: contents;
  }

  .several .group > :deep(*) {
    grid-column: var(--start);
  }

  .several .double > :deep(*) {
    grid-column: var(--start) / span 2;
  }

  .several .double > :deep(:nth-child(odd of .field)) {
    grid-column: var(--start);
  }

  .several .double > :deep(:nth-child(even of .field)) {
    grid-column: calc(var(--start) + 1);
  }

  .several h3 {
    grid-row: 1;
  }

  .several .whole {
    display: grid;
    grid-column: 1 / -1;
    grid-template-columns: subgrid;
    /* The same as around it, or its columns would be a little off. */
    column-gap: inherit;
    margin-top: var(--space-2);
  }

  .several .whole > :deep(*) {
    grid-column: auto;
  }

  .several .whole h3 {
    grid-row: auto;
    grid-column: 1 / -1;
  }

  /* As many lines as two fields: next to them, it would push their lines apart. */
  .several :deep(.sums) {
    grid-row: span 6;
  }
}
</style>
