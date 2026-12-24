<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Print, Project } from '@/api/client';
import { useMeasures } from '@/i18n/format';

/** What one object came to, what the prints of a project cost together, and the part that gave nothing. */
const props = defineProps<{
  /** The last one first. */
  prints: Print[];
  /** How many objects they made. Nothing when no file says what an object is made of. */
  made: Project['made'];
  /** Whether something else is bought for each object: its price is not in here. */
  hardware?: boolean;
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
  const parts = [t('prints.count', all.length), seconds && duration(seconds), grams && weight(grams)].filter(Boolean);
  return parts.map((part, at) => (at < parts.length - 1 ? `${part}, ` : part));
});

/** What gave something, then what did not: the prints that failed, and of the others the objects that did. */
const shares = computed(() => {
  const lost = sum(counted.value, (one) => one.lost_cost);
  const objects = sum(counted.value, (one) => one.failed_pieces.length);
  const whole = (result: Print['result']) =>
    counted.value.filter((one) => one.result === result && !one.failed_pieces.length && one.lost_cost).length;
  const said = [
    objects && t('prints.lost_objects', objects),
    whole('partial') && t('prints.lost_partial', whole('partial')),
    whole('failed') && t('prints.lost_failed', whole('failed')),
  ];
  // Cents that were rounded one print after the other.
  const good = Math.max(0, total.value - lost);
  return [
    { lost: false, cost: good, said: t('prints.for_good') },
    { lost: true, cost: lost, said: said.filter(Boolean).join(', ') },
  ].filter(({ cost }) => cost >= 0.005);
});
/** When everything came out well, there is nothing to compare. */
const lost = computed(() => shares.value.some((one) => one.lost));
const object = computed(() => {
  const { made, hardware } = props;
  if (!made) return undefined;
  if (made.each === null) return { is: t('prints.complete_object'), worth: t('prints.none_yet'), about: t('prints.so_far') };
  const about = [t('prints.objects_made', made.objects), hardware && t('prints.no_hardware')].filter(Boolean).join(', ');
  return { is: t('prints.each_object'), worth: money(made.each, made.currency), about };
});
const left = computed(() => props.prints.length - counted.value.length);
</script>

<template>
  <!-- With a single print, its line already says it. -->
  <div v-if="prints.length > 1 && total" class="spent">
    <div class="two">
      <p v-if="object" class="head">
        <span class="muted">{{ object.is }}</span>
        <strong>{{ object.worth }}</strong>
        <span class="muted">{{ object.about }}</span>
      </p>
      <p class="head">
        <span class="muted">{{ t('prints.spent') }}</span>
        <strong>{{ price(total) }}</strong>
        <span class="muted"><span v-for="part in about" :key="part" class="part">{{ part }}</span></span>
      </p>
    </div>
    <template v-if="lost">
      <div class="bar" aria-hidden="true">
        <span v-for="one in shares" :key="one.said" :class="{ lost: one.lost }" :style="{ flexGrow: one.cost }" />
      </div>
      <ul class="two">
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

.two {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
}

.head {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
}

.head strong {
  font-size: var(--text-xl);
  font-weight: var(--weight-title);
  line-height: 1.2;
}

/* A number stays with its unit. */
.part {
  display: inline-block;
  white-space: pre;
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
