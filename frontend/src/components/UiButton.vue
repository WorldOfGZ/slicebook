<script setup lang="ts">
withDefaults(
  defineProps<{
    variant?: 'primary' | 'secondary' | 'quiet' | 'danger';
    type?: 'button' | 'submit';
    /** Work in progress: the button stays focusable but ignores clicks. */
    busy?: boolean;
  }>(),
  { variant: 'secondary', type: 'button' },
);
const emit = defineEmits<{ click: [event: MouseEvent] }>();
</script>

<template>
  <button
    class="button"
    :class="variant"
    :type="type"
    :aria-disabled="busy || undefined"
    :aria-busy="busy || undefined"
    @click="busy ? $event.preventDefault() : emit('click', $event)"
  >
    <slot />
  </button>
</template>

<style scoped>
.button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  min-height: var(--touch);
  padding: var(--space-2) var(--space-6);
  border: 0;
  border-radius: var(--radius-pill);
  background: var(--surface-control);
  font-weight: var(--weight-strong);
  cursor: pointer;
  transition: background-color var(--duration);
}

.button:hover {
  background: var(--surface-hover);
}

.primary {
  background: var(--action);
  color: var(--on-action);
}

.primary:hover {
  background: var(--action-hover);
}

.danger {
  background: var(--danger);
  color: var(--on-danger);
}

.danger:hover {
  background: var(--danger-hover);
}

.quiet {
  background: transparent;
}

.button:disabled,
.button[aria-disabled='true'] {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
