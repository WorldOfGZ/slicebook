<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { FilamentUse } from '@/api/client';
import { useDates, useMeasures } from '@/i18n/format';

/** What was used month after month, or year after year: what gave something, and above it what was lost. */
const props = defineProps<{ steps: FilamentUse['steps']; yearly?: boolean; small?: boolean }>();
const { t } = useI18n();
const { weight } = useMeasures();
const { month, monthName, year } = useDates();

/** More names than this run into each other on a phone. */
const MANY = 6;

/** Round numbers, up to the first one that is over the highest column. */
const scale = computed(() => {
  const highest = Math.max(1, ...props.steps.map(({ grams }) => grams));
  const most = props.small ? 3 : 4;
  const power = 10 ** Math.floor(Math.log10(highest));
  // Under a gram, two lines would say the same thing.
  const step = [0.1, 0.2, 0.5, 1, 2, 5].map((one) => one * power).find((one) => one >= 1 && Math.ceil(highest / one) <= most) ?? highest;
  return Array.from({ length: Math.ceil(highest / step) + 1 }, (_, at) => at * step);
});
const top = computed(() => scale.value.at(-1) ?? 1);
const share = (grams: number) => `${(100 * grams) / top.value}%`;

const columns = computed(() => {
  const highest = Math.max(...props.steps.map(({ grams }) => grams));
  return props.steps.map((one, at) => ({
    ...one,
    good: Math.max(0, one.grams - one.lost),
    name: props.yearly ? year(one.start) : monthName(one.start),
    whole: props.yearly ? year(one.start) : month(one.start),
    highest: one.grams > 0 && one.grams === highest,
    // Its words never leave the drawing: they are more to its right at the start, to its left at the end.
    side: (at + 0.5) / props.steps.length,
  }));
});
</script>

<template>
  <div class="columns" :class="{ small }">
    <div class="lines" aria-hidden="true">
      <span v-for="tick in scale.slice(1)" :key="tick" :style="{ bottom: share(tick) }" />
    </div>
    <div class="axis" aria-hidden="true">
      <span v-for="tick in scale" :key="tick" :style="{ bottom: share(tick) }">{{ weight(tick) }}</span>
    </div>
    <ol :class="{ many: columns.length > MANY }">
      <li v-for="one in columns" :key="one.start" :style="{ '--side': one.side, '--top': share(one.grams) }">
        <!-- A finger or the keyboard gets the numbers as well. -->
        <button type="button">
          <span class="visually-hidden">{{ t('filament.step', { when: one.whole, weight: weight(one.grams) }) }}{{ one.lost ? `, ${t('filament.of_it_lost', { weight: weight(one.lost) })}` : '' }}</span>
          <span v-if="one.highest" class="value" aria-hidden="true">{{ weight(one.grams) }}</span>
          <span v-if="one.lost" class="lost" :class="{ alone: !one.good }" :style="{ height: share(one.lost) }" />
          <span v-if="one.good" class="good" :class="{ alone: !one.lost }" :style="{ height: share(one.good) }" />
        </button>
        <span class="tip" aria-hidden="true">
          <strong>{{ one.whole }}</strong>
          <span>{{ weight(one.grams) }}</span>
          <span v-if="one.lost" class="danger">{{ t('filament.of_it_lost', { weight: weight(one.lost) }) }}</span>
        </span>
        <span class="name" aria-hidden="true">{{ one.name }}</span>
      </li>
    </ol>
  </div>
</template>

<style scoped>
.columns {
  --height: 13.75rem;

  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 0 var(--space-3);
  container-type: inline-size;
  padding-top: var(--space-2);
}

.small {
  --height: 7rem;
}

.axis {
  position: relative;
  grid-area: 1 / 1;
  width: 3rem;
  height: var(--height);
}

.axis span {
  position: absolute;
  right: 0;
  transform: translateY(50%);
}

.axis span,
.name {
  color: var(--text-muted);
  font-size: var(--text-xs);
  white-space: nowrap;
}

.lines,
ol {
  position: relative;
  grid-area: 1 / 2;
}

ol {
  display: grid;
  grid-auto-columns: minmax(0, 1fr);
  grid-auto-flow: column;
  height: var(--height);
  margin: 0 0 var(--space-6);
  padding: 0;
  border-bottom: 1px solid var(--line-control);
  list-style: none;
}

.lines {
  height: var(--height);
}

.lines span {
  position: absolute;
  inset-inline: 0;
  height: 1px;
  background: var(--line);
}

/* All of its height answers, and not only what is drawn. Not positioned: its words are placed in the whole drawing. */
button {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: end;
  gap: 2px;
  width: 100%;
  height: var(--height);
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
}

button:focus-visible {
  outline: var(--focus-ring);
  outline-offset: -2px;
}

.good,
.lost {
  flex: none;
  width: min(1.5rem, 64%);
  /* A little is not nothing. */
  min-height: 2px;
}

.good {
  background: var(--text);
}

/* Hatched: red is never the only difference. */
.lost {
  background: repeating-linear-gradient(135deg, var(--danger) 0 2px, color-mix(in srgb, var(--danger) 40%, transparent) 2px 5px);
}

.lost,
.good.alone {
  border-radius: 4px 4px 0 0;
}

.value {
  padding-inline: var(--space-1);
  background: var(--chart-surface, var(--surface-page));
  font-size: var(--text-xs);
  font-weight: var(--weight-strong);
  line-height: 1.2;
  white-space: nowrap;
}

.tip {
  position: absolute;
  z-index: 1;
  bottom: calc(var(--top) + var(--space-2));
  left: calc(var(--side) * 100%);
  display: none;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--text);
  color: var(--surface-page);
  font-size: var(--text-sm);
  white-space: nowrap;
  pointer-events: none;
  transform: translateX(calc(var(--side) * -100%));
}

.tip strong {
  font-weight: var(--weight-strong);
}

button:hover + .tip,
button:focus-visible + .tip {
  display: grid;
}

.name {
  display: grid;
  justify-content: center;
  padding-top: var(--space-1);
}

@container (width < 38rem) {
  .many li:nth-child(even) .name {
    visibility: hidden;
  }
}
</style>
