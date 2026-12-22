<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, useId, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import type { SearchHit } from '@/api/client';
import { addressOf, find, useDescription } from '@/search';

import FileName from './FileName.vue';
import UiIcon from './UiIcon.vue';

/**
 * Search from anywhere: always there on a computer, behind a magnifier on a smaller screen. The
 * first results come while one types, and Enter shows them all.
 */
const PAUSE = 250;
const FIRST = 6;

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const describe = useDescription();
const id = useId();

const words = ref('');
const hits = ref<SearchHit[]>();
/** The list is out, and on a small screen the field too. */
const listed = ref(false);
const unfolded = ref(false);
/** The result that the arrows are on. The line after the last one shows them all. */
const at = ref(-1);

const first = computed(() => hits.value?.slice(0, FIRST) ?? []);
const all = computed(() => ({ path: '/search', query: { q: words.value.trim() } }));
const lines = computed(() => (first.value.length ? first.value.length + 1 : 0));

let asked = 0;
let waiting = 0;
async function search(): Promise<void> {
  const q = words.value.trim();
  asked += 1;
  const turn = asked;
  at.value = -1;
  if (!q) {
    hits.value = undefined;
    return;
  }
  try {
    const found = await find(q);
    // An answer that comes late must not replace the one of the last words.
    if (turn === asked) hits.value = found;
  } catch {
    // The page of results says what is wrong.
    if (turn === asked) hits.value = undefined;
  }
}
function onInput(): void {
  listed.value = true;
  clearTimeout(waiting);
  waiting = window.setTimeout(search, PAUSE);
}
onBeforeUnmount(() => clearTimeout(waiting));

function close(): void {
  listed.value = unfolded.value = false;
  at.value = -1;
}

const input = useTemplateRef<HTMLInputElement>('input');
const magnifier = useTemplateRef<HTMLButtonElement>('magnifier');
async function unfold(): Promise<void> {
  unfolded.value = true;
  await nextTick();
  input.value?.focus();
  input.value?.select();
}
async function fold(): Promise<void> {
  close();
  await nextTick();
  magnifier.value?.focus();
}

function show(): void {
  if (!words.value.trim()) return;
  const hit = first.value[at.value];
  clearTimeout(waiting);
  // An answer that is still on its way would open the list again.
  asked += 1;
  void router.push(hit ? addressOf(hit) : all.value);
  close();
  input.value?.blur();
}

function onKey(event: KeyboardEvent): void {
  if (event.isComposing) return;
  if (event.key === 'Escape' && (listed.value || unfolded.value)) {
    event.preventDefault();
    if (unfolded.value) void fold();
    else close();
  }
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step || !lines.value) return;
  event.preventDefault();
  listed.value = true;
  // From the field, which counts as a place of its own, to the last line and back.
  at.value = ((at.value + 1 + step + lines.value + 1) % (lines.value + 1)) - 1;
}

const box = useTemplateRef<HTMLElement>('box');
function onLeave(event: FocusEvent): void {
  if (!box.value?.contains(event.relatedTarget as Node | null)) listed.value = false;
}

// The page of results has its words in the address: "back" finds them again.
watch(
  () => route.fullPath,
  () => {
    close();
    words.value = route.path === '/search' ? (route.query.q?.toString() ?? '') : '';
    hits.value = undefined;
  },
  { immediate: true },
);
</script>

<template>
  <button
    v-show="!unfolded"
    ref="magnifier"
    type="button"
    class="magnifier"
    :aria-label="t('search.title')"
    :aria-expanded="unfolded"
    @click="unfold"
  >
    <UiIcon name="search" />
  </button>
  <form ref="box" role="search" :class="{ unfolded }" @submit.prevent="show" @focusout="onLeave">
    <div class="field">
      <UiIcon name="search" />
      <input
        ref="input"
        v-model="words"
        type="search"
        role="combobox"
        maxlength="200"
        autocomplete="off"
        autocapitalize="none"
        spellcheck="false"
        enterkeyhint="search"
        aria-autocomplete="list"
        :aria-label="t('search.field')"
        :placeholder="t('search.placeholder')"
        :aria-expanded="listed && lines > 0"
        :aria-controls="`${id}-list`"
        :aria-activedescendant="at < 0 ? undefined : `${id}-${at}`"
        @input="onInput"
        @focus="listed = true"
        @keydown="onKey"
      />
    </div>
    <button type="button" class="cancel" @click="fold">{{ t('common.cancel') }}</button>
    <div v-show="listed && hits && words.trim()" class="results">
      <div v-show="first.length" :id="`${id}-list`" role="listbox" :aria-label="t('search.results')">
        <RouterLink
          v-for="(hit, index) in first"
          :id="`${id}-${index}`"
          :key="index"
          role="option"
          tabindex="-1"
          :aria-selected="index === at"
          :to="addressOf(hit)"
          @click="close"
        >
          <strong><FileName :name="hit.title" /></strong>
          <span class="muted">{{ describe(hit) }}</span>
          <span v-if="hit.excerpt" class="muted excerpt">{{ hit.excerpt }}</span>
        </RouterLink>
        <RouterLink
          v-if="first.length"
          :id="`${id}-${first.length}`"
          role="option"
          tabindex="-1"
          class="all"
          :aria-selected="at === first.length"
          :to="all"
          @click="close"
        >
          {{ t('search.all', hits?.length ?? 0) }}
        </RouterLink>
      </div>
      <p v-if="!first.length" class="muted none">{{ t('search.none') }}</p>
    </div>
    <p class="visually-hidden" role="status">
      {{ listed && hits ? (hits.length ? t('search.found', hits.length) : t('search.none')) : '' }}
    </p>
  </form>
</template>

<style scoped>
.magnifier {
  display: grid;
  place-items: center;
  width: var(--touch);
  height: var(--touch);
  margin-left: auto;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: none;
  font-size: var(--text-lg);
  cursor: pointer;
}

.magnifier:hover {
  background: var(--surface-hover);
}

/* Over the whole header of a small screen, once unfolded */
form {
  position: absolute;
  z-index: 2;
  inset: 0;
  display: none;
  align-items: end;
  gap: var(--space-3);
  padding: var(--space-3) var(--gutter) 0;
  background: var(--surface-page);
}

form.unfolded {
  display: flex;
}

.field {
  display: flex;
  flex: 1;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
  min-height: var(--touch);
  padding-left: var(--space-4);
  border-radius: var(--radius-pill);
  background: var(--surface-raised);
}

.field:focus-within {
  outline: var(--focus-ring);
  outline-offset: 2px;
}

.field .icon {
  flex: none;
}

input {
  flex: 1;
  min-width: 0;
  min-height: var(--touch);
  padding: 0 var(--space-4) 0 0;
  border: 0;
  border-radius: var(--radius-pill);
  background: none;
  outline: none;
}

/* The cross of the browser, without the blue of the browser */
input::-webkit-search-cancel-button {
  filter: grayscale(1);
}

input::placeholder {
  color: var(--text-muted);
  opacity: 1;
}

.cancel {
  min-height: var(--touch);
  padding: 0;
  border: 0;
  background: none;
  font-weight: var(--weight-strong);
  cursor: pointer;
}

.results {
  position: absolute;
  inset: calc(100% + var(--space-2)) var(--gutter) auto;
  max-height: min(32rem, 100dvh - 10rem);
  padding: var(--space-1);
  overflow-y: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--surface-raised);
}

.results a {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  padding: var(--space-2) var(--space-3);
  border-radius: calc(var(--radius-md) - var(--space-1));
  text-decoration: none;
}

.results a:hover,
.results a[aria-selected='true'] {
  background: var(--surface-hover);
}

.results .muted {
  font-size: var(--text-sm);
}

.excerpt {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.results .all {
  align-items: center;
  min-height: var(--touch);
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

.none {
  padding: var(--space-3);
}

@media (width >= 64rem) {
  .magnifier,
  .cancel {
    display: none;
  }

  form,
  form.unfolded {
    position: relative;
    inset: auto;
    display: flex;
    flex: 1;
    max-width: 30rem;
    margin-left: auto;
    padding: 0;
    background: none;
  }

  .results {
    inset-inline: 0;
  }
}
</style>
