<script setup lang="ts">
import UiIcon from './UiIcon.vue';

/** A small number that goes up and down, with what it counts. */
const props = withDefaults(
  defineProps<{
    /** What it is the number of, then what each button does. */
    label: string;
    less: string;
    more: string;
    /** The number and its word: "2 objects". */
    text: string;
    min?: number;
    max: number;
  }>(),
  { min: 0 },
);
const value = defineModel<number>({ required: true });
/** The buttons stay under the keyboard at both ends. */
const step = (by: number) => {
  const next = value.value + by;
  if (next >= props.min && next <= props.max) value.value = next;
};
</script>

<template>
  <div class="stepper" role="group" :aria-label="label">
    <button type="button" :aria-label="less" :aria-disabled="value <= min || undefined" @click="step(-1)"><UiIcon name="minus" /></button>
    <span aria-live="polite">{{ text }}</span>
    <button type="button" :aria-label="more" :aria-disabled="value >= max || undefined" @click="step(1)"><UiIcon name="plus" /></button>
  </div>
</template>

<style scoped>
.stepper {
  display: inline-flex;
  align-items: center;
  border-radius: var(--radius-pill);
  background: var(--surface-control);
  font-weight: var(--weight-strong);
}

/* It does not move when a number gets a second digit. */
span {
  min-width: 5.25rem;
  text-align: center;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

button {
  display: grid;
  place-items: center;
  width: var(--touch);
  height: var(--touch);
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: none;
  cursor: pointer;
}

button:hover {
  background: var(--surface-hover);
}

button[aria-disabled] {
  background: none;
  color: var(--line-control);
  cursor: default;
}

.icon {
  stroke-width: 2.2;
}
</style>
