<script setup lang="ts">
import { computed } from 'vue';

import { type LabelFormat, LABELS } from '@/label';

import UiQrCode from './UiQrCode.vue';

/** A label: its code, and enough words to do without a phone. As wide as there is room for, or in real millimetres once printed. */
const props = defineProps<{ format: LabelFormat; address: string; code: string; title: string; lines: readonly string[] }>();
const size = computed(() => {
  const { width, height, margin } = LABELS[props.format];
  return { '--width': width, '--height': height, '--margin': margin };
});
</script>

<template>
  <div class="place" :style="size">
    <div class="label">
      <UiQrCode class="code" :value="address" :label="code" sturdy />
      <div class="words">
        <strong>{{ title }}</strong>
        <span v-for="line in lines" :key="line">{{ line }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.place {
  container-type: inline-size;
}

/* Paper is white, whatever the theme. */
.label {
  --mm: calc(100cqw / var(--width));

  display: grid;
  grid-template-columns: calc((var(--height) - 2 * var(--margin)) * var(--mm) * 0.86) minmax(0, 1fr);
  align-items: center;
  gap: calc(1.5 * var(--mm));
  box-sizing: border-box;
  height: calc(var(--height) * var(--mm));
  padding: calc(var(--margin) * var(--mm));
  overflow: hidden;
  background: var(--qr-paper);
  color: var(--qr-ink);
  font-size: calc(2.4 * var(--mm));
  line-height: 1.2;
}

.code {
  width: 100%;
  border-radius: 0;
}

.words {
  display: grid;
  gap: calc(0.7 * var(--mm));
}

.words > * {
  display: -webkit-box;
  overflow: hidden;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}

strong {
  font-size: calc(3.2 * var(--mm));
  font-weight: var(--weight-title);
  line-height: 1.1;
}

@media print {
  .place {
    width: calc(var(--width) * 1mm);
    container-type: normal;
  }

  .label {
    --mm: 1mm;
  }
}
</style>
