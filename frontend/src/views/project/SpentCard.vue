<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Print } from '@/api/client';
import { useMeasures } from '@/i18n/format';

/** What the prints of a project cost together, and the part of it that gave nothing. */
const props = defineProps<{
  /** The last one first. */
  prints: Print[];
}>();
const { t } = useI18n();
const { duration, money, weight } = useMeasures();

const sum = (all: readonly Print[], of: (print: Print) => number | null | undefined) =>
  all.reduce((total, one) => total + (of(one) ?? 0), 0);
const spent = (all: readonly Print[]) => sum(all, ({ cost }) => cost?.total);

/** The one of today: amounts of two currencies do not add up. */
const currency = computed(() => props.prints.find(({ cost }) => cost)?.cost?.currency);
const counted = computed(() => props.prints.filter(({ cost }) => cost && cost.currency === currency.value));
const total = computed(() => spent(counted.value));
const price = (value: number) => (currency.value ? money(value, currency.value) : '');

const about = computed(() => {
  const all = counted.value;
  // A sum that lacks one of them would be wrong, and nobody would know.
  const whole = (of: (print: Print) => number | null) => (all.every((one) => of(one) !== null) ? sum(all, of) : 0);
  const [seconds, grams] = [whole((one) => one.seconds), whole((one) => one.grams)];
  return [t('prints.count', all.length), seconds && duration(seconds), grams && weight(grams)].filter(Boolean).join(', ');
});

/** What came out well, then what did not. */
const shares = computed(() => {
  const of = (...results: Print['result'][]) => {
    const all = counted.value.filter(({ result }) => results.includes(result));
    const said = results.flatMap((result) => {
      const n = all.filter((one) => one.result === result).length;
      return n ? t(`prints.spent_${result}`, n) : [];
    });
    return { lost: !results.includes('success'), cost: spent(all), said: said.join(', ') };
  };
  return [of('success'), of('partial', 'failed')].filter(({ said }) => said);
});
/** When everything came out well, there is nothing to compare. */
const lost = computed(() => shares.value.some((one) => one.lost));
const left = computed(() => props.prints.length - counted.value.length);
</script>

<template>
  <!-- With a single print, its line already says it. -->
  <div v-if="prints.length > 1 && total" class="spent">
    <p class="head">
      <span class="visually-hidden">{{ t('prints.spent') }}</span>
      <strong>{{ price(total) }}</strong>
      <span class="muted">{{ about }}</span>
    </p>
    <template v-if="lost">
      <div class="bar" aria-hidden="true">
        <span v-for="one in shares" :key="one.said" :class="{ lost: one.lost }" :style="{ flexGrow: one.cost }" />
      </div>
      <ul>
        <li v-for="one in shares" :key="one.said" :class="{ lost: one.lost }">
          <strong>{{ price(one.cost) }}</strong>
          <span class="muted">{{ one.said }}</span>
        </li>
      </ul>
    </template>
    <p v-if="left" class="muted">{{ t('prints.spent_without', { n: left, currency }, left) }}</p>
  </div>
</template>

<style scoped>
.spent {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-3);
  padding: var(--space-4);
  border-radius: var(--radius-md);
  background: var(--surface-raised);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 0 var(--space-4);
}

.head strong {
  font-size: var(--text-xl);
  font-weight: var(--weight-title);
  line-height: 1.2;
}

.bar {
  display: flex;
  gap: 2px;
  height: 0.625rem;
  overflow: hidden;
  border-radius: var(--radius-pill);
}

/* A small part stays in sight. */
.bar span {
  min-width: 0.25rem;
  flex-basis: 0;
  background: var(--text);
}

.bar .lost {
  background: var(--danger);
}

ul {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: grid;
  grid-template-columns: 0.625rem minmax(0, 1fr);
  /* Both start at the same height, even when one of them needs a second line. */
  align-content: start;
  gap: 0 var(--space-2);
}

/* In the middle of the first line, however many there are. */
li::before {
  height: 0.625rem;
  margin-top: calc((1lh - 0.625rem) / 2);
  border-radius: 2px;
  background: currentColor;
  content: '';
}

li strong {
  font-weight: var(--weight-strong);
}

li .muted {
  grid-column: 2;
}

li.lost {
  color: var(--danger);
}

.muted {
  color: var(--text-muted);
  font-size: var(--text-sm);
}
</style>
