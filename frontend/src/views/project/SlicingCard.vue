<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Details } from '@/api/client';

import { useSlicing } from './slicing';
import SlicingDialog from './SlicingDialog.vue';

/** What a print is known by, in four settings. The others are one click away. */
const props = defineProps<{
  details: Details;
  /** Names the file in the window. */
  file: string;
}>();
const { t } = useI18n();
const { essentials } = useSlicing();

const open = ref(false);
const tiles = computed(() => essentials(props.details));
/** The four of them are then not true everywhere. */
const own = computed(() => {
  const all = props.details.slicing?.objects ?? [];
  const whole = all.filter(({ top }) => !top).flatMap(({ names }) => names);
  // One that also has some for a part of its height is still one.
  const partly = new Set(all.filter(({ top }) => top).flatMap(({ names }) => names));
  return whole.length + [...partly].filter((name) => !whole.includes(name)).length;
});
</script>

<template>
  <section class="box" :aria-label="t('slicing.title')">
    <h3>{{ t('slicing.title') }}</h3>
    <dl>
      <div v-for="{ name, value, more } in tiles" :key="name">
        <dt>{{ name }}</dt>
        <dd>
          <strong>{{ value }}</strong>{{ ' ' }}
          <span v-if="more">{{ more }}</span>
        </dd>
      </div>
    </dl>
    <p v-if="own" class="muted">{{ t('slicing.own', own) }}</p>
    <button type="button" @click="open = true">{{ t('slicing.see') }}</button>
    <SlicingDialog v-model:open="open" :details="details" :file="file" />
  </section>
</template>

<style scoped>
/* As the card of a print */
.box {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--surface-raised);
}

h3 {
  font-size: var(--text-md);
}

dl {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-3) var(--space-4);
  margin: 0;
}

dt,
dd span,
.muted,
button {
  font-size: var(--text-sm);
}

dt,
dd span {
  color: var(--text-muted);
}

dd {
  display: grid;
  margin: 0;
  overflow-wrap: anywhere;
}

strong {
  font-weight: var(--weight-strong);
}

button {
  justify-self: start;
  min-height: 1.75rem;
  padding: 0;
  border: 0;
  background: none;
  font-weight: var(--weight-strong);
  text-align: left;
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}
</style>
