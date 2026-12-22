<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Spool } from '@/api/client';
import SpoolPicture from '@/components/SpoolPicture.vue';
import { useMeasures } from '@/i18n/format';
import { byWeight, isLow } from '@/spools';

import { useSpare } from './spare';

/** Next to the shelves until a spool is chosen: those that run out, and whether another one waits. */
const props = defineProps<{ spools: Spool[]; names: Map<string, string> }>();
const emit = defineEmits<{ open: [spool: Spool] }>();
const { t } = useI18n();
const { weight } = useMeasures();
const spareText = useSpare();

const low = computed(() => byWeight(props.spools).filter(isLow));
</script>

<template>
  <h2>{{ t(low.length ? 'filament.running_out' : 'filament.none_low') }}</h2>
  <ul v-if="low.length">
    <li v-for="spool in low" :key="spool.id">
      <button type="button" @click="emit('open', spool)">
        <SpoolPicture :spool="spool" />
        <span class="text">
          <strong>{{ names.get(spool.id) }}</strong>
          <span class="low">{{ weight(spool.left ?? 0) }}</span>
          <span class="muted">{{ spareText(spool, spools) }}</span>
        </span>
      </button>
    </li>
  </ul>
  <p class="muted">{{ t('filament.choose') }}</p>
</template>

<style scoped>
ul {
  margin: 0;
  padding: 0;
  border-bottom: 1px solid var(--line);
  list-style: none;
}

li {
  border-top: 1px solid var(--line);
}

button {
  display: grid;
  grid-template-columns: 6rem minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
  width: 100%;
  padding: var(--space-3) 0;
  border: 0;
  background: none;
  text-align: left;
  cursor: pointer;
}

button:hover strong {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

.text {
  display: grid;
}

strong {
  font-weight: var(--weight-strong);
}

.low {
  color: var(--warning);
  font-weight: var(--weight-strong);
}

.low,
.muted {
  font-size: var(--text-sm);
}
</style>
