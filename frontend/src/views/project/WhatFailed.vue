<script setup lang="ts">
import { computed, useId } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Plate, Point } from '@/api/client';
import UiCheck from '@/components/UiCheck.vue';
import UiField from '@/components/UiField.vue';
import { useMeasures } from '@/i18n/format';

import { boxOf, drawable, type Numbered, numbered } from './pieces';

/** From how many objects on a list takes too long: people touch them on the plan. */
const MANY = 9;

/**
 * What a partial print lost: the objects of its plate, seen from above and in a list. When its file does
 * not tell them apart, a weight.
 */
const props = defineProps<{
  plate?: Plate;
  bed: Point[];
  /** In grams, for the whole print. */
  used: number;
  /** What the objects that failed took of it. Nothing while nobody said it. */
  lost?: number;
  /** The objects that the printer stopped. */
  stopped: string[];
  /** About what a gram came to. */
  rate?: { price: number; currency: string };
}>();
/** Their labels. */
const failed = defineModel<string[]>('failed', { required: true });
/** Grams, when nothing better is known. */
const typed = defineModel<string>('typed', { required: true });
const { t } = useI18n();
const { grams, money, together } = useMeasures();

const pieces = computed(() => numbered(props.plate?.pieces ?? []));
/** One object is the whole plate: there is nothing to tell apart. */
const several = computed(() => pieces.value.length > 1);
const weighed = computed(() => several.value && pieces.value.every((one) => typeof one.grams === 'number'));
const isFailed = ({ label }: Numbered) => failed.value.includes(label);
const many = computed(() => pieces.value.length >= MANY && drawable(pieces.value));
function toggle({ label }: Numbered, on = !failed.value.includes(label)): void {
  failed.value = [...failed.value.filter((one) => one !== label), ...(on ? [label] : [])];
}

const hatching = useId();
/** The bed from above. Its back is at the top, as in slicers and on printers. */
const plan = computed(() => {
  if (!several.value || !drawable(pieces.value)) return undefined;
  // What lies next to the bed stays in sight.
  const [left, bottom, right, top] = boxOf([...props.bed, ...pieces.value.flatMap(({ outline }) => outline)]);
  const size = Math.max(right - left, top - bottom);
  const edge = size / 40;
  const draw = (points: readonly Point[]) => points.map(([x = 0, y = 0]) => `${x - left},${top - y}`).join(' ');
  return {
    box: [-edge, -edge, right - left + 2 * edge, top - bottom + 2 * edge].join(' '),
    bed: draw(props.bed),
    line: size / 30,
    pieces: pieces.value.map((piece) => {
      const [x, y, far, high] = boxOf(piece.outline);
      return {
        piece,
        points: draw(piece.outline),
        x: (x + far) / 2 - left,
        y: top - (y + high) / 2,
        // As large as the object allows, and never too small to read.
        text: Math.min(size / 14, Math.max(size / 26, Math.min(far - x, high - y) * 0.6)),
      };
    }),
  };
});

const nameOf = ({ name, number }: Numbered) => name || t('prints.object', { number });
/** Nobody has to look twice for what the printer already knows. */
function noteOf(piece: Numbered): string | undefined {
  if (!props.stopped.includes(piece.label)) return undefined;
  const alone = failed.value.length === 1 && isFailed(piece) && props.lost !== undefined && props.lost < (piece.grams ?? 0);
  return alone ? t('prints.stopped_at', { weight: grams(props.lost ?? 0) }) : t('prints.stopped', 1);
}
/** What only the plan can tick, in words. */
const said = computed(() => {
  const [first] = pieces.value;
  const alike = first?.name && pieces.value.every(({ name }) => name === first.name);
  const n = pieces.value.length;
  const bad = pieces.value.filter(isFailed);
  const list = together(bad.map((one) => (alike || !one.name ? String(one.number) : t('prints.numbered', { ...one }))));
  const known = bad.length > 0 && bad.every(({ label }) => props.stopped.includes(label));
  return {
    all: alike ? t('prints.times', { name: first.name, n }) : t('prints.objects', n),
    failed: bad.length > 0 && t('prints.failed_ones', { list }, bad.length),
    help: [known && t('prints.stopped', bad.length), t('prints.touch')].filter(Boolean).join(' '),
  };
});
</script>

<template>
  <!-- Each object has its box, in the plan or in the list. -->
  <!-- eslint-disable vuejs-accessibility/no-static-element-interactions -->
  <div class="lost">
    <fieldset v-if="several">
      <legend>{{ t('prints.what_failed') }}</legend>
      <div class="both" :class="{ listed: !plan, many }">
        <svg
          v-if="plan"
          :viewBox="plan.box"
          v-bind="many ? { role: 'group', 'aria-label': t('prints.plan') } : { 'aria-hidden': true }"
        >
          <defs>
            <pattern :id="hatching" :width="plan.line" :height="plan.line" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect class="tint" :width="plan.line" :height="plan.line" />
              <rect class="stripe" :width="plan.line / 3" :height="plan.line" />
            </pattern>
          </defs>
          <polygon v-if="plan.bed" class="bed" :points="plan.bed" />
          <!-- The list has a box for the others: a keyboard meets each object once. -->
          <g
            v-for="{ piece, points, x, y, text } in plan.pieces"
            :key="piece.label"
            class="piece"
            :class="{ failed: isFailed(piece) }"
            v-bind="many
              ? { role: 'checkbox', tabindex: 0, 'aria-checked': isFailed(piece), 'aria-label': `${piece.number}, ${nameOf(piece)}` }
              : { 'aria-hidden': true }"
            @click="toggle(piece)"
            @keydown.space.prevent="toggle(piece)"
          >
            <polygon :points="points" :fill="isFailed(piece) ? `url(#${hatching})` : undefined" />
            <circle v-if="isFailed(piece)" :cx="x" :cy="y" :r="text * 0.85" />
            <text :x="x" :y="y" :font-size="text">{{ piece.number }}</text>
          </g>
        </svg>
        <div v-if="many" class="said">
          <p class="name">{{ said.all }}</p>
          <p v-if="said.failed">{{ said.failed }}</p>
          <p class="muted">{{ said.help }}</p>
        </div>
        <ul v-else>
          <li v-for="piece in pieces" :key="piece.label">
            <UiCheck :model-value="isFailed(piece)" :label="nameOf(piece)" :hint="noteOf(piece)" @update:model-value="toggle(piece, $event)">
              <span class="numbered"><b v-if="plan">{{ piece.number }}</b><span>{{ nameOf(piece) }}</span></span>
            </UiCheck>
            <span v-if="piece.grams" class="weight">{{ grams(piece.grams) }}</span>
          </li>
        </ul>
      </div>
    </fieldset>
    <div v-if="!weighed" class="typed">
      <UiField v-model="typed" :label="t('prints.lost_grams')" type="number" inputmode="decimal" min="0" :max="used || undefined" step="any" />
    </div>
    <!-- Without a weight there is nothing to share out. -->
    <p v-if="used" class="sum" role="status">
      <span>{{ t('prints.lost', { part: grams(lost ?? used), weight: grams(used) }) }}</span>
      <span v-if="rate">{{ t('prints.about', { price: money((lost ?? used) * rate.price, rate.currency) }) }}</span>
    </p>
    <p v-if="lost === undefined" class="muted">{{ t(weighed ? 'prints.none_failed' : 'prints.none_typed') }}</p>
  </div>
</template>

<style scoped>
.lost,
fieldset,
ul {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
}

.lost {
  gap: var(--space-3);
}

fieldset {
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

legend {
  margin-bottom: var(--space-2);
  padding: 0;
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.both {
  display: grid;
  grid-template-columns: 12.5rem minmax(0, 1fr);
  align-items: start;
  gap: var(--space-4);
}

.listed {
  grid-template-columns: minmax(0, 1fr);
}

/* Small objects, with fewer words next to them. */
.many {
  grid-template-columns: 15rem minmax(0, 1fr);
}

.said {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-1);
  overflow-wrap: anywhere;
}

/* The plan */
svg {
  display: block;
  width: 100%;
  border-radius: var(--radius-sm);
  background: var(--surface-control);
}

.bed {
  fill: none;
  stroke: var(--line-control);
  stroke-width: 1px;
  vector-effect: non-scaling-stroke;
}

.piece {
  cursor: pointer;
}

.piece polygon {
  stroke: var(--text);
  stroke-width: 2px;
  stroke-linejoin: round;
  vector-effect: non-scaling-stroke;
}

.piece:not(.failed) polygon {
  fill: var(--surface-raised);
}

.piece:not(.failed):hover polygon {
  fill: var(--surface-hover);
}

.piece text {
  fill: var(--text);
  font-weight: var(--weight-title);
  text-anchor: middle;
  dominant-baseline: central;
  user-select: none;
}

.piece.failed polygon {
  stroke: var(--danger);
}

.piece.failed circle,
.stripe {
  fill: var(--danger);
}

.tint {
  fill: color-mix(in srgb, var(--danger) 22%, transparent);
}

.piece.failed text {
  fill: var(--on-danger);
}

.piece:focus-visible {
  outline: none;
}

.piece:focus-visible polygon {
  stroke-width: 5px;
}

/* The list */
ul {
  --check-indent: 2.25ch;

  margin: 0;
  padding: 0;
  list-style: none;
}

/* Numbers go with a plan. */
.listed ul {
  --check-indent: 0ch;
}

li {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 0 var(--space-3);
  padding-block: var(--space-2);
  border-top: 1px solid var(--line);
}

li:first-child {
  padding-top: 0;
  border-top: 0;
}

.numbered {
  display: grid;
  grid-template-columns: var(--check-indent) minmax(0, 1fr);
  font-weight: normal;
}

.listed .numbered {
  grid-template-columns: minmax(0, 1fr);
}

b,
.name {
  font-weight: var(--weight-strong);
}

/* As tall as the box, to be on the line of the name. */
.weight {
  color: var(--text-muted);
  font-size: var(--text-sm);
  line-height: 1.5rem;
}

.muted {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.typed {
  max-width: 12.5rem;
}

.sum {
  display: flex;
  justify-content: space-between;
  gap: 0 var(--space-4);
  padding-top: var(--space-3);
  border-top: 1px solid var(--line);
  color: var(--danger);
  font-weight: var(--weight-strong);
}

@media (width < 40rem) {
  .both,
  .many {
    grid-template-columns: minmax(0, 1fr);
  }

  /* Many objects take the whole width: a finger touches them. */
  .both:not(.many) svg {
    max-width: 15rem;
  }
}
</style>
