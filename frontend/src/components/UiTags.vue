<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useId, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import UiIcon from './UiIcon.vue';

/**
 * Several short words, each one removed or added on its own. Those used elsewhere are offered
 * below, so that the same thing does not end up with two names.
 */
const props = defineProps<{
  label: string;
  hint?: string;
  /** Words used elsewhere, the most common first. */
  known?: string[];
  max?: number;
}>();
const tags = defineModel<string[]>({ required: true });

const OFFERED = 8;
/** Longer than a tap or a click. */
const TAP = 300;

const { t } = useI18n();
const id = useId();
const text = ref('');
const said = ref('');
const input = useTemplateRef<HTMLInputElement>('input');

const clean = (word: string) => word.trim().replace(/\s+/g, ' ').toLowerCase();
const full = computed(() => tags.value.length >= (props.max ?? Infinity));
const offered = computed(() => {
  const start = clean(text.value);
  return (props.known ?? [])
    .filter((tag) => !tags.value.includes(tag) && tag.includes(start))
    .slice(0, OFFERED);
});

function add(words: string): void {
  const wanted = words.split(/[,;\n]/).map(clean).filter(Boolean);
  const next = [...new Set([...tags.value, ...wanted])].slice(0, props.max);
  if (next.length > tags.value.length) said.value = t('tags.added', { tag: next.at(-1) });
  tags.value = next;
  text.value = '';
}

function remove(tag: string): void {
  tags.value = tags.value.filter((one) => one !== tag);
  said.value = t('tags.removed', { tag });
  input.value?.focus();
}

function pick(tag: string): void {
  add(tag);
  input.value?.focus();
}

/**
 * Whoever leaves the field is done with the word. It takes room once it is added, and moves what is
 * below: the button that is being pressed would no longer be there at the end of the tap.
 */
let leaving = 0;
const stay = () => clearTimeout(leaving);
function leave(): void {
  stay();
  leaving = window.setTimeout(() => add(text.value), TAP);
}
/** The form that is sent takes the word with it. */
function onSubmit({ target }: Event): void {
  if (target === input.value?.form) add(text.value);
}
onMounted(() => document.addEventListener('submit', onSubmit, true));
onBeforeUnmount(() => {
  stay();
  document.removeEventListener('submit', onSubmit, true);
});

/** A comma adds what comes before it, also when a phone or a paste brings it. */
function onInput(): void {
  if (/[,;\n]/.test(text.value)) add(text.value);
}

function onKey(event: KeyboardEvent): void {
  // Some languages are typed with a window of their own, which has its own Enter key.
  if (event.isComposing) return;
  if (event.key === 'Enter' && text.value.trim()) {
    // The form is sent by the next one.
    event.preventDefault();
    add(text.value);
  } else if (event.key === 'Backspace' && !text.value && tags.value.length) {
    remove(tags.value.at(-1) as string);
  }
}
</script>

<template>
  <div class="field">
    <label :for="id">{{ label }}</label>
    <!-- A click anywhere in the frame writes, as in any field. -->
    <!-- eslint-disable-next-line vuejs-accessibility/click-events-have-key-events, vuejs-accessibility/no-static-element-interactions -->
    <div class="frame" @click.self="input?.focus()">
      <span v-for="tag in tags" :key="tag" class="tag">
        {{ tag }}
        <button type="button" :aria-label="t('tags.remove', { tag })" @click="remove(tag)">
          <UiIcon name="close" />
        </button>
      </span>
      <input
        :id="id"
        ref="input"
        v-model="text"
        type="text"
        maxlength="40"
        autocomplete="off"
        autocapitalize="none"
        enterkeyhint="enter"
        :readonly="full"
        :aria-describedby="hint ? `${id}-hint` : undefined"
        @input="onInput"
        @keydown="onKey"
        @focus="stay"
        @blur="leave"
      />
    </div>
    <p v-if="hint" :id="`${id}-hint`" class="hint">{{ hint }}</p>
    <div v-if="offered.length && !full" class="known" role="group" :aria-label="t('tags.known')">
      <span class="hint" aria-hidden="true">{{ t('tags.known') }}</span>
      <!-- Before the field loses the focus, which would add the letters typed so far. -->
      <button
        v-for="tag in offered"
        :key="tag"
        type="button"
        class="offer"
        @pointerdown.prevent
        @click="pick(tag)"
      >
        {{ tag }}
      </button>
    </div>
    <p class="visually-hidden" role="status">{{ said }}</p>
  </div>
</template>

<style scoped>
.field {
  display: grid;
  gap: var(--space-1);
}

label {
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.frame {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-1);
  min-height: var(--touch);
  padding: var(--space-1);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
  cursor: text;
}

.frame:focus-within {
  outline: var(--focus-ring);
  outline-offset: 2px;
}

.tag {
  display: flex;
  align-items: center;
  min-width: 0;
  padding-left: var(--space-3);
  border-radius: var(--radius-pill);
  background: var(--surface-raised);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.tag button {
  display: grid;
  flex: none;
  place-items: center;
  width: 2.25rem;
  height: 2.25rem;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: none;
  cursor: pointer;
}

.tag button:hover {
  background: var(--surface-hover);
}

input {
  flex: 1 1 6rem;
  min-width: 0;
  min-height: 2.25rem;
  padding: 0 var(--space-2);
  border: 0;
  background: none;
  outline: none;
}

.hint {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.known {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-1);
}

.offer {
  min-height: 2.25rem;
  padding: 0 var(--space-3);
  border: 0;
  border-radius: var(--radius-pill);
  background: var(--surface-control);
  font-size: var(--text-sm);
  cursor: pointer;
}

.offer:hover {
  background: var(--surface-hover);
}
</style>
