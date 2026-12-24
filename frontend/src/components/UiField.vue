<script setup lang="ts">
import { computed, ref, useAttrs, useId } from 'vue';
import { useI18n } from 'vue-i18n';

defineOptions({ inheritAttrs: false });
const props = defineProps<{
  label: string;
  hint?: string;
  error?: string;
  /** Under a visible name, the label is only read aloud. */
  bare?: boolean;
}>();
const value = defineModel<string>({ default: '' });

const { t } = useI18n();
const attrs = useAttrs();
/** A password can be shown, which is safer than typing it twice on a phone. */
const shown = ref(false);
const id = useId();
const describedBy = computed(
  () =>
    [props.error && `${id}-error`, props.hint && `${id}-hint`].filter(Boolean).join(' ') ||
    undefined,
);
</script>

<template>
  <div class="field">
    <div class="label" :class="{ 'visually-hidden': bare }">
      <label :for="id">{{ label }}</label>
      <slot name="help" />
    </div>
    <div class="control">
      <input
        :id="id"
        v-model="value"
        v-bind="attrs"
        :type="shown ? 'text' : ((attrs.type as string) ?? 'text')"
        :aria-invalid="error ? true : undefined"
        :aria-describedby="describedBy"
      />
      <button v-if="attrs.type === 'password'" type="button" :aria-pressed="shown" @click="shown = !shown">
        {{ t('common.show') }}
      </button>
    </div>
    <div class="notes">
      <slot name="below" />
      <p v-if="error" :id="`${id}-error`" class="error">{{ error }}</p>
      <p v-if="hint" :id="`${id}-hint`" class="hint">{{ hint }}</p>
      <slot name="after" />
    </div>
  </div>
</template>

<style scoped>
.field,
.notes {
  display: grid;
  gap: var(--space-1);
}

/* Next to others, a field shares their lines (UiFieldGroups). */
.field {
  grid-row: var(--field-span, auto);
  grid-template-rows: var(--field-lines, none);
}

.notes:empty {
  display: none;
}

.label {
  display: flex;
  align-items: center;
  align-self: var(--field-label, auto);
  gap: var(--space-1);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

input {
  width: 100%;
  min-height: var(--touch);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
}

.control {
  position: relative;
}

.control button {
  position: absolute;
  inset: 0 0 0 auto;
  min-width: var(--touch);
  padding: 0 var(--space-3);
  border: 0;
  border-radius: var(--radius-sm);
  background: none;
  font-size: var(--text-sm);
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}

.control button[aria-pressed='true'] {
  font-weight: var(--weight-strong);
}

.control:has(button) input {
  padding-right: 5rem;
}

input[aria-invalid] {
  border-color: var(--danger);
}

.hint,
.error {
  font-size: var(--text-sm);
}

.hint {
  color: var(--text-muted);
}

.error {
  color: var(--danger);
}
</style>
