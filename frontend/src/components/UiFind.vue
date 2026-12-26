<script setup lang="ts">
import UiIcon from './UiIcon.vue';

/** Narrows the list that is under it while someone types. The label is only read aloud. */
defineProps<{ label: string; hint: string }>();
const value = defineModel<string>({ required: true });
</script>

<template>
  <div class="find">
    <UiIcon name="search" />
    <input
      v-model="value"
      type="search"
      maxlength="120"
      autocomplete="off"
      autocapitalize="none"
      spellcheck="false"
      enterkeyhint="search"
      :aria-label="label"
      :placeholder="hint"
    />
  </div>
</template>

<style scoped>
.find {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
  padding-left: var(--space-3);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
}

.find:focus-within {
  outline: var(--focus-ring);
  outline-offset: 2px;
}

.icon {
  flex: none;
}

input {
  flex: 1;
  min-width: 0;
  min-height: calc(var(--touch) - 2px);
  padding: 0 var(--space-3) 0 0;
  border: 0;
  outline: none;
  background: none;
  text-overflow: ellipsis;
}

input::placeholder {
  color: var(--text-muted);
  opacity: 1;
}

/* The cross of the browser, without the blue of the browser */
input::-webkit-search-cancel-button {
  filter: grayscale(1);
}
</style>
