<script setup lang="ts">
import {
  ListboxContent,
  ListboxFilter,
  ListboxGroup,
  ListboxGroupLabel,
  ListboxItem,
  ListboxItemIndicator,
  ListboxRoot,
  PopoverContent,
  PopoverPortal,
  PopoverRoot,
  PopoverTrigger,
} from 'reka-ui';
import { computed, ref, useId, useTemplateRef } from 'vue';

import type { Painted } from '@/looks';
import { plainWords } from '@/plain';

import UiIcon from './UiIcon.vue';
import UiSwatch from './UiSwatch.vue';

export interface Choice {
  value: string;
  label: string;
  /** Under its name. */
  about?: string;
  /** After it, in the list only: the field has little room. */
  more?: string;
  painted?: Painted;
  /** What speaks against it, in a word. It can still be chosen. */
  warning?: string | undefined;
  /** Those that follow each other with the same one are under its name. */
  group?: string;
  /** What it is found by. Without any, it is only there while nobody searches. */
  words?: string;
}

/**
 * One choice among many that have a colour, and more to say than a name: what the list of the
 * browser cannot show. For words alone, UiSelect is better.
 */
const props = defineProps<{
  /** Only read aloud: a visible name is above. */
  label: string;
  choices: readonly Choice[];
  /** The name of the search, what to type in it, and what to say when nothing is found. */
  search: string;
  hint: string;
  empty: string;
  /** In the field, when what is chosen has no colour of its own. */
  painted?: Painted;
}>();
const value = defineModel<string>({ required: true });
const id = useId();
const panel = useTemplateRef<HTMLElement>('panel');

/** Up to this many are seen at once: there is nothing to search. */
const FEW = 6;
const open = ref(false);
const typed = ref('');
const many = computed(() => props.choices.length > FEW);
const chosen = computed(() => props.choices.find((one) => one.value === value.value));
const shown = computed(() => {
  const words = plainWords(typed.value);
  if (!words.length) return props.choices;
  return props.choices.filter((one) => {
    const own = plainWords(one.words ?? '').join(' ');
    return words.every((word) => own.includes(word));
  });
});
const groups = computed(() => [...Map.groupBy(shown.value, ({ group }) => group)]);
/** What a search leaves of a single group needs no title. */
const titled = computed(() => !typed.value.trim() || groups.value.filter(([name]) => name).length > 1);

function toggle(now: boolean): void {
  typed.value = '';
  open.value = now;
}
/** On a phone, the keyboard would cover the list: it waits for a finger on the search. */
function onFocus(event: Event): void {
  if (!many.value || !window.matchMedia('(pointer: coarse)').matches) return;
  event.preventDefault();
  panel.value?.focus();
}
function pick(picked: unknown): void {
  value.value = picked as string;
  toggle(false);
}
</script>

<template>
  <PopoverRoot :open="open" @update:open="toggle">
    <span :id="`${id}-label`" class="visually-hidden">{{ label }}</span>
    <!-- The list is named after its button: the short name, without what is chosen. -->
    <PopoverTrigger class="field" :aria-label="label" :aria-labelledby="`${id}-label ${id}-value`">
      <UiSwatch v-if="painted ?? chosen?.painted" class="swatch" v-bind="(painted ?? chosen?.painted)!" />
      <span :id="`${id}-value`" class="text">
        <span class="name">{{ chosen?.label }}</span>
        <span v-if="chosen?.about" class="about">{{ chosen.about }}</span>
      </span>
      <UiIcon name="down" />
    </PopoverTrigger>
    <PopoverPortal>
      <PopoverContent align="start" :side-offset="4" :collision-padding="16" @open-auto-focus="onFocus">
        <!-- Styles need an element of this file: the library loads its own later, without them. -->
        <div ref="panel" class="panel" :class="{ many }" tabindex="-1">
          <ListboxRoot
            as-child
            :model-value="value"
            selection-behavior="replace"
            highlight-on-hover
            @update:model-value="pick"
          >
            <div class="inside">
              <div v-if="many" class="search">
                <UiIcon name="search" />
                <ListboxFilter
                  v-model="typed"
                  :aria-label="search"
                  :placeholder="hint"
                  autocomplete="off"
                  spellcheck="false"
                />
              </div>
              <ListboxContent as-child>
                <div class="list" :aria-label="label">
                  <component
                    :is="titled && name ? ListboxGroup : 'div'"
                    v-for="[name, own] in groups"
                    :key="name ?? ''"
                    v-bind="titled && name ? {} : { role: 'presentation' }"
                  >
                    <ListboxGroupLabel v-if="titled && name" as-child>
                      <p class="group">{{ name }}</p>
                    </ListboxGroupLabel>
                    <ListboxItem v-for="one in own" :key="one.value" as-child :value="one.value">
                      <div class="choice">
                        <UiSwatch v-if="one.painted" class="swatch" v-bind="one.painted" />
                        <span class="text">
                          <span class="name">{{ one.label }}</span>
                          <span v-if="one.about || one.more" class="about">
                            {{ [one.about, one.more].filter(Boolean).join(', ') }}
                          </span>
                        </span>
                        <span v-if="one.warning" class="warning">{{ one.warning }}</span>
                        <ListboxItemIndicator as-child><UiIcon name="check" /></ListboxItemIndicator>
                      </div>
                    </ListboxItem>
                  </component>
                </div>
              </ListboxContent>
              <p class="empty" role="status">{{ shown.length ? '' : empty }}</p>
            </div>
          </ListboxRoot>
        </div>
      </PopoverContent>
    </PopoverPortal>
  </PopoverRoot>
</template>

<style scoped>
.field,
.choice {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  width: 100%;
  min-height: var(--touch);
  text-align: left;
  cursor: pointer;
}

.field {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
}

.swatch {
  width: 1.5rem;
  height: 1.5rem;
}

.text {
  display: grid;
  flex: 1;
  min-width: 0;
}

.name {
  font-weight: var(--weight-strong);
}

.about {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

/* The field keeps its height whatever the name. The list says it whole. */
.field .name,
.field .about {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.choice .text {
  overflow-wrap: anywhere;
}

.icon {
  flex: none;
}

/* On a phone, as wide as the window that it opens from. */
.panel {
  display: grid;
  width: calc(100vw - 2 * var(--space-4));
  max-height: var(--reka-popover-content-available-height);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-md);
  /* It covers what is below, often another field: neither the grey of a field, nor the one of a window. */
  background: var(--surface-hover);
}

/* The same height whatever is found: nothing moves under the finger while someone types. */
.many {
  height: min(26rem, var(--reka-popover-content-available-height));
}

.inside {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  min-height: 0;
  padding: var(--space-2);
}

.search {
  display: flex;
  flex: none;
  align-items: center;
  gap: var(--space-2);
  padding-left: var(--space-3);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
}

.search:focus-within {
  outline: var(--focus-ring);
  outline-offset: -1px;
}

.search input {
  flex: 1;
  min-width: 0;
  min-height: var(--touch);
  padding: 0 var(--space-3) 0 0;
  border: 0;
  outline: none;
  background: none;
}

.list {
  min-height: 0;
  overflow-y: auto;
  outline: none;
}

.group {
  padding: var(--space-2) var(--space-3) var(--space-1);
  color: var(--text-muted);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.choice {
  padding: var(--space-1) var(--space-3);
  border-radius: var(--radius-sm);
}

.choice[data-highlighted] {
  background: var(--surface-raised);
  outline: none;
}

.warning {
  flex: none;
  color: var(--warning);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.empty {
  padding: var(--space-2) var(--space-3);
  color: var(--text-muted);
}

/* It stays there without a word: a screen reader only says what changes in a place that it knows. */
.empty:empty {
  margin-top: calc(var(--space-2) * -1);
  padding: 0;
}

@media (width >= 40rem) {
  .panel {
    width: var(--reka-popover-trigger-width);
  }
}
</style>
