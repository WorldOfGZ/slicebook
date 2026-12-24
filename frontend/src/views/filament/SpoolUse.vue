<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Spool } from '@/api/client';
import { useDates, useMeasures } from '@/i18n/format';

import { monthsOf, useFilamentUse } from './use';
import UseColumns from './UseColumns.vue';
import UseFigures from './UseFigures.vue';

/** What a spool gave these last twelve months, and how long the rest lasts at this pace. */
const props = defineProps<{ spool: Spool }>();
const { t } = useI18n();
const { weight } = useMeasures();
const { monthLong } = useDates();
/** Nothing is said when it cannot be read: the rest of the card says enough. */
const { answer } = useFilamentUse(() => true, () => props.spool.id);
const use = computed(() => answer.value?.use);

/** More than two years is as good as for ever. */
const MOST = 24;
/** With a single month, one large object would pass for a habit. */
const pace = computed(() => {
  if (!answer.value?.use.first || props.spool.left === null) return undefined;
  const { end, use: { first, steps: [start], total } } = answer.value;
  const months = monthsOf(answer.value.use, end);
  if (months < 2 || !total.grams || !start) return undefined;
  const each = total.grams / months;
  const lasts = Math.round(Math.max(0, props.spool.left) / each);
  return {
    lasts:
      lasts < 1 ? t('filament.lasts_little')
      : lasts > MOST ? t('filament.lasts_years', MOST / 12)
      : t('filament.lasts', lasts),
    said: new Date(first) < new Date(start.start)
      ? t('filament.pace', { weight: weight(each) })
      : t('filament.pace_since', { weight: weight(each), month: monthLong(first) }),
  };
});
const figures = computed(() => {
  const total = use.value?.total;
  if (!total) return [];
  return [
    { name: t('filament.used_part'), value: weight(total.grams) },
    { name: t('filament.lost'), value: weight(total.lost), danger: total.lost > 0 },
    ...(pace.value ? [{ name: t('filament.left_for'), value: pace.value.lasts }] : []),
  ];
});
</script>

<template>
  <section v-if="use?.prints">
    <h3>{{ t('filament.use_of_year') }}</h3>
    <UseFigures :figures="figures" tight />
    <UseColumns :steps="use.steps" small />
    <p v-if="pace" class="muted">{{ pace.said }}</p>
  </section>
</template>

<style scoped>
section {
  --chart-surface: var(--surface-raised);

  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-3);
}

.muted {
  color: var(--text-muted);
  font-size: var(--text-sm);
}
</style>
