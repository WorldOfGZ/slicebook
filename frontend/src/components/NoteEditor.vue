<script setup lang="ts">
import { ToolbarButton, ToolbarRoot } from 'reka-ui';
import { nextTick, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import { block, type Edit, enter, link, mark, type Writing } from '@/writing';

import MarkdownText from './MarkdownText.vue';
import UiIcon, { type IconName } from './UiIcon.vue';
import UiTextArea from './UiTextArea.vue';

/**
 * Writes Markdown, with buttons for those who do not know it. What it becomes stands next to it
 * where there is room, and takes its place on a small screen.
 */
defineProps<{ label: string; hint: string; maxlength: string; previewed: boolean }>();
const text = defineModel<string>({ required: true });
const { t } = useI18n();
const editor = useTemplateRef<HTMLElement>('editor');

const TOOLS: { name: string; icon: IconName; key?: string; act: (now: Writing) => Edit }[] = [
  { name: 'bold', icon: 'bold', key: 'b', act: (now) => mark(now, 'bold') },
  { name: 'italic', icon: 'italic', key: 'i', act: (now) => mark(now, 'italic') },
  { name: 'heading', icon: 'heading', act: (now) => block(now, 'heading') },
  { name: 'list', icon: 'list', act: (now) => block(now, 'list') },
  { name: 'numbers', icon: 'numbers', act: (now) => block(now, 'numbers') },
  { name: 'quote', icon: 'quote', act: (now) => block(now, 'quote') },
  { name: 'link', icon: 'link', key: 'k', act: link },
];
const APPLE = /Mac|iPhone|iPad/.test(navigator.userAgent);
const told = (name: string, key?: string) =>
  t(`notes.${name}`) + (key ? ` (${APPLE ? '\u2318' : 'Ctrl+'}${key.toUpperCase()})` : '');

/** Change the text as if it was typed, so that the browser can undo it. */
async function change(work: (now: Writing) => Edit | undefined): Promise<boolean> {
  const field = editor.value?.querySelector('textarea');
  if (!field) return false;
  const { value, selectionStart, selectionEnd } = field;
  const edit = work({ text: value, start: selectionStart, end: selectionEnd });
  if (!edit) return false;
  field.focus();
  field.setSelectionRange(edit.from, edit.to);
  // Said to be on its way out, but nothing else keeps the history of a field.
  const typed = edit.insert
    ? document.execCommand?.('insertText', false, edit.insert)
    : document.execCommand?.('delete');
  if (!typed) {
    field.setRangeText(edit.insert, edit.from, edit.to);
    field.dispatchEvent(new Event('input', { bubbles: true }));
  }
  await nextTick();
  field.setSelectionRange(edit.start, edit.end);
  return true;
}

function onKey(event: KeyboardEvent): void {
  // Enter may only accept a word that an input method proposes.
  if (event.isComposing) return;
  if (event.key === 'Enter' && !event.shiftKey && !event.ctrlKey && !event.metaKey) {
    const field = event.target as HTMLTextAreaElement;
    const now = { text: field.value, start: field.selectionStart, end: field.selectionEnd };
    if (!enter(now)) return;
    event.preventDefault();
    void change(enter);
    return;
  }
  if (!(APPLE ? event.metaKey : event.ctrlKey) || event.altKey || event.shiftKey) return;
  const tool = TOOLS.find(({ key }) => key === event.key.toLowerCase());
  if (!tool) return;
  event.preventDefault();
  void change(tool.act);
}
</script>

<template>
  <div ref="editor" class="editor" :class="{ previewed }">
    <UiTextArea v-model="text" class="tall" :label="label" :hint="hint" :maxlength="maxlength" @keydown="onKey">
      <ToolbarRoot class="tools" :aria-label="t('notes.tools')">
        <!-- The text keeps the focus, and a phone its keyboard. -->
        <ToolbarButton
          v-for="{ name, icon, key, act } in TOOLS"
          :key="name"
          :aria-label="t(`notes.${name}`)"
          :title="told(name, key)"
          @mousedown.prevent
          @click="change(act)"
        >
          <UiIcon :name="icon" />
        </ToolbarButton>
      </ToolbarRoot>
    </UiTextArea>
    <section class="result" :aria-label="t('notes.preview')">
      <p class="heading" aria-hidden="true">{{ t('notes.preview') }}</p>
      <div class="page" tabindex="0">
        <MarkdownText v-if="text.trim()" :text="text" />
        <p v-else class="muted">{{ t('notes.preview_empty') }}</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.editor {
  /* As much as there is, once the title and the buttons are on screen */
  --tall: max(8rem, min(40dvh, 100dvh - 32rem));

  display: grid;
  grid-template-columns: minmax(0, 1fr);
}

.tools {
  display: flex;
  flex-wrap: wrap;
  border: 1px solid var(--line-control);
  border-bottom: 0;
  border-radius: var(--radius-sm) var(--radius-sm) 0 0;
}

.tools button {
  display: grid;
  place-items: center;
  width: var(--touch);
  height: var(--touch);
  padding: 0;
  border: 0;
  border-radius: var(--radius-sm);
  background: none;
  cursor: pointer;
}

.tools button:hover {
  background: var(--surface-hover);
}

.editor :deep(.tall) {
  min-height: var(--tall);
  border-top-left-radius: 0;
  border-top-right-radius: 0;
}

.result {
  display: none;
  grid-template-rows: auto minmax(0, 1fr);
  gap: var(--space-1);
}

.previewed > :first-child {
  display: none;
}

.previewed .result {
  display: grid;
}

.heading {
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.page {
  min-height: var(--tall);
  max-height: 50dvh;
  padding: var(--space-3);
  overflow-y: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
}

/* Side by side: what is typed, and what it becomes */
@media (width >= 64rem) {
  .editor {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--space-6);
  }

  .previewed > :first-child,
  .result {
    display: grid;
  }

  .page {
    /* As tall as the field and its buttons, whatever it grows to */
    height: 0;
    min-height: 100%;
    max-height: none;
  }
}
</style>
