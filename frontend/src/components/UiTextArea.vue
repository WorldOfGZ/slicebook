<script setup lang="ts">
import { useId } from 'vue';

/** A text of several lines. It grows with what is typed. */
defineOptions({ inheritAttrs: false });
defineProps<{ label: string; hint?: string }>();
const value = defineModel<string>({ default: '' });
const id = useId();
</script>

<template>
  <div class="area">
    <label :for="id">{{ label }}</label>
    <div>
      <!-- Buttons that act on the text -->
      <slot />
      <textarea
        :id="id"
        v-model="value"
        v-bind="$attrs"
        :aria-describedby="hint ? `${id}-hint` : undefined"
      />
    </div>
    <p v-if="hint" :id="`${id}-hint`" class="hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.area {
  display: grid;
  gap: var(--space-1);
}

label {
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

textarea {
  display: block;
  width: 100%;
  min-height: 5.5rem;
  max-height: 50dvh;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
  resize: vertical;
  field-sizing: content;
}

.hint {
  color: var(--text-muted);
  font-size: var(--text-sm);
}
</style>
