<script setup lang="ts">
import { ref, watch } from 'vue';
import { I18nT, useI18n } from 'vue-i18n';

import { api, type Spool, unwrap, type WorkedSettings } from '@/api/client';
import { useDates } from '@/i18n/format';

import { useSlicing } from '../project/slicing';

/** What a filament printed well with, on this spool or on another one of the same. Nobody typed it. */
const props = defineProps<{ spool: Spool }>();
const { t } = useI18n();
const { day } = useDates();
const { heats, surface } = useSlicing();

/** Those that are left were tried once or twice. */
const SHOWN = 3;
const worked = ref<WorkedSettings[]>([]);
watch(
  () => props.spool.id,
  async (id) => {
    worked.value = [];
    const { name, material } = props.spool;
    try {
      const found = await unwrap(api.GET('/api/v1/prints/settings', { params: { query: { name, material } } }));
      if (props.spool.id === id) worked.value = found.slice(0, SHOWN);
    } catch {
      // The rest of the card says enough.
    }
  },
  { immediate: true },
);
const describe = ({ prints, printer, surface: on, profile }: WorkedSettings) =>
  [t('filament.worked_prints', prints), printer, on && surface(on), profile].filter(Boolean).join(', ');
</script>

<template>
  <section v-if="worked.length">
    <h3>{{ t('filament.worked') }}</h3>
    <ul>
      <li v-for="(one, index) in worked" :key="index">
        <strong>{{ heats(one) }}</strong>
        <span class="muted">{{ describe(one) }}</span>
        <I18nT keypath="filament.worked_last" tag="span" scope="global" class="muted">
          <template #project>
            <RouterLink :to="`/projects/${one.project_id}`">{{ one.project }}</RouterLink>
          </template>
          <template #date>{{ day(one.printed_at) }}</template>
        </I18nT>
      </li>
    </ul>
  </section>
</template>

<style scoped>
section,
li {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
}

section {
  gap: var(--space-2);
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  padding-block: var(--space-2);
  border-top: 1px solid var(--line);
  overflow-wrap: anywhere;
}

strong {
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
}
</style>
