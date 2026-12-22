<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { Spool } from '@/api/client';
import SpoolPicture from '@/components/SpoolPicture.vue';
import { useMeasures } from '@/i18n/format';
import { isLow } from '@/spools';

/** Spools that stand on a shelf, as many as fit, then on the next one. */
defineProps<{
  spools: Spool[];
  names: Map<string, string>;
  /** How many the longest board has to hold: all of them have its length. */
  most: number;
  /** More about each one, before its weight. */
  about: (spool: Spool) => string[];
  /** The one whose card is next to the shelves, null when none is chosen. Without it, a card opens in a window. */
  current?: string | null;
}>();
const emit = defineEmits<{ open: [spool: Spool] }>();
const { t } = useI18n();
const { weight } = useMeasures();
</script>

<template>
  <ul :style="{ '--most': most }">
    <li v-for="spool in spools" :key="spool.id">
      <button type="button" :aria-haspopup="current === undefined ? 'dialog' : undefined" :aria-pressed="current === undefined ? undefined : spool.id === current" @click="emit('open', spool)">
        <span class="window"><SpoolPicture :spool="spool" /></span>
        <span class="text">
          <strong>{{ names.get(spool.id) }}</strong>
          <span class="muted" :class="{ low: isLow(spool) }">
            {{ [...about(spool), spool.left === null ? t('filament.unknown') : weight(spool.left)].join(', ') }}
            <span v-if="isLow(spool)" class="visually-hidden">{{ t('filament.low') }}</span>
          </span>
        </span>
      </button>
    </li>
  </ul>
</template>

<style scoped>
/* The boards are drawn behind the list, one for each line, so that the last one is whole too. */
ul {
  --picture: 7.5rem;
  --label: 4rem;
  --line-height: calc(var(--picture) + var(--label));
  --top: calc(var(--picture) - 3.5rem);

  display: grid;
  --narrowest: 6.75rem;

  /* As many as fit, but no more than there are: a pixel less, or rounding would lose one. */
  grid-template-columns: repeat(auto-fill, minmax(max(var(--narrowest), 100% / var(--most) - 1px), 1fr));
  grid-auto-rows: var(--line-height);
  max-width: calc(var(--most) * 19rem);
  margin: 0;
  padding: 0;
  /* What a spool casts beyond the end of its board falls on nothing. */
  overflow: clip;
  background: repeating-linear-gradient(
    transparent 0 var(--top),
    var(--surface-raised) var(--top) var(--picture),
    var(--line-control) var(--picture) calc(var(--picture) + var(--space-2)),
    transparent calc(var(--picture) + var(--space-2)) var(--line-height)
  );
  list-style: none;
}

li {
  min-width: 0;
}

button {
  display: grid;
  grid-template-rows: var(--picture) minmax(0, 1fr);
  width: 100%;
  height: 100%;
  padding: 0;
  border: 0;
  background: none;
  text-align: left;
  cursor: pointer;
}

.window {
  position: relative;
  /* The shadow stops at the edge of the board, not at the next spool. */
  clip-path: inset(-2rem -8rem 0 -2rem);
  pointer-events: none;
}

/* The picture has a margin for the shadow: the spool stands at the left of its place. */
.window > .spool {
  position: absolute;
  bottom: -2.1rem;
  left: 50%;
  width: 13.5rem;
  transform: translateX(-38%);
}

.text {
  position: relative;
  display: grid;
  align-content: start;
  padding: calc(var(--space-2) + var(--space-1)) var(--space-1) 0 var(--space-3);
  line-height: 1.3;
}

.text > * {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

strong {
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
}

.low {
  color: var(--warning);
  font-weight: var(--weight-strong);
}

/* The end of the board under the one that is shown, in yellow */
button[aria-pressed='true'] .text::before {
  position: absolute;
  top: 0;
  right: 0;
  left: 0;
  height: var(--space-2);
  background: var(--action);
  content: '';
}

button:hover strong {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

@media (width >= 64rem) {
  ul {
    --picture: 8.75rem;
    --narrowest: 10.5rem;
  }

  .window > .spool {
    bottom: -2.5rem;
    width: 16.5rem;
    transform: translateX(-41%);
  }

  .text {
    padding-left: var(--space-6);
  }

  strong {
    font-size: var(--text-md);
  }
}
</style>
