<script setup lang="ts" generic="T extends string">
import { useId } from 'vue';

/** A choice between two or three views, always in sight. */
defineProps<{ label: string; options: readonly { value: T; label: string }[] }>();
const value = defineModel<T>({ required: true });
const name = useId();
</script>

<template>
  <fieldset>
    <legend class="visually-hidden">{{ label }}</legend>
    <label v-for="option in options" :key="option.value">
      <input v-model="value" type="radio" :name="name" :value="option.value" />
      <span>{{ option.label }}</span>
    </label>
  </fieldset>
</template>

<style scoped>
fieldset {
  display: grid;
  grid-auto-columns: 1fr;
  grid-auto-flow: column;
  min-width: 0;
  margin: 0;
  padding: 2px;
  border: 0;
  border-radius: var(--radius-pill);
  background: var(--surface-control);
}

label {
  position: relative;
  display: grid;
  cursor: pointer;
}

input {
  position: absolute;
  inset: 0;
  margin: 0;
  opacity: 0;
  cursor: pointer;
}

span {
  display: grid;
  place-items: center;
  min-height: calc(var(--touch) - 4px);
  padding: 0 var(--space-4);
  border-radius: var(--radius-pill);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
  white-space: nowrap;
}

/* Something else may stand at the end of the last one. */
label:last-of-type span {
  padding-right: var(--segments-end, var(--space-4));
}

label:hover span {
  background: var(--surface-hover);
}

input:checked + span {
  background: var(--text);
  color: var(--surface-page);
}

input:focus-visible + span {
  outline: var(--focus-ring);
  outline-offset: 2px;
}
</style>
