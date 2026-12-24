<script setup lang="ts">
withDefaults(
  defineProps<{
    variant?: 'primary' | 'secondary' | 'muted' | 'quiet' | 'danger' | 'danger-quiet';
    type?: 'button' | 'submit';
    /** Work in progress: the button stays focusable but ignores clicks. */
    busy?: boolean;
    /** A download, or another page: the button is then a link. */
    href?: string;
  }>(),
  { variant: 'secondary', type: 'button', href: undefined },
);
const emit = defineEmits<{ click: [event: MouseEvent] }>();
</script>

<template>
  <a
    v-if="href"
    class="button"
    :class="variant"
    :href="href"
    :aria-disabled="busy || undefined"
    :aria-busy="busy || undefined"
    @click="busy ? $event.preventDefault() : emit('click', $event)"
  ><slot /></a>
  <button
    v-else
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
  /* A row of a list sets --button-side to something smaller. */
  padding: var(--space-2) var(--button-side, var(--space-6));
  border: 0;
  border-radius: var(--radius-pill);
  background: var(--surface-control);
  font-weight: var(--weight-strong);
  text-decoration: none;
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

/* Greyed, but it answers: with the reason, and what to do about it. */
.muted {
  background: color-mix(in srgb, var(--surface-control) 45%, transparent);
  color: var(--text-muted);
  font-weight: normal;
}

.quiet,
.danger-quiet {
  background: transparent;
}

/* It only opens the window that asks for confirmation. */
.danger-quiet {
  color: var(--danger);
}

.button:disabled,
.button[aria-disabled='true'] {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
