import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import { defineComponent, ref } from 'vue';

import NoteEditor from '@/components/NoteEditor.vue';
import { block, type Block, type Edit, enter, link, mark, type Mark, type Writing } from '@/writing';

/** A text where [ and ] stand around what is selected, or | where the cursor is. */
function read(shown: string): Writing {
  const start = shown.search(/[[|]/);
  const text = shown.replace(/[[\]|]/g, '');
  return { text, start, end: shown.includes('|') ? start : shown.indexOf(']') - 1 };
}
function apply(shown: string, work: (now: Writing) => Edit | undefined): string | undefined {
  const now = read(shown);
  const edit = work(now);
  if (!edit) return undefined;
  const text = now.text.slice(0, edit.from) + edit.insert + now.text.slice(edit.to);
  if (edit.start === edit.end) return `${text.slice(0, edit.start)}|${text.slice(edit.start)}`;
  return `${text.slice(0, edit.start)}[${text.slice(edit.start, edit.end)}]${text.slice(edit.end)}`;
}

describe('the buttons of the note editor', () => {
  it.each<[Mark, string, string]>([
    ['bold', 'Glue it [well].', 'Glue it **[well]**.'],
    // Twice is back to the start, however it was selected.
    ['bold', 'Glue it **[well]**.', 'Glue it [well].'],
    ['bold', 'Glue it [**well**].', 'Glue it [well].'],
    // A double click takes the space with the word.
    ['bold', 'Glue [it ]well', 'Glue **[it]** well'],
    ['bold', 'Glue |', 'Glue **|**'],
    ['bold', 'Glue **|**', 'Glue |'],
    ['italic', '[slowly]', '_[slowly]_'],
    ['italic', '**[slowly]**', '**_[slowly]_**'],
  ])('%s: %s', (as, before, after) => {
    expect(apply(before, (now) => mark(now, as))).toBe(after);
  });

  it.each<[Block, string, string]>([
    ['heading', 'Print\nAssem|bly', 'Print\n# Assembly|'],
    ['heading', '## Assembly|', 'Assembly|'],
    ['list', 'Screws\n[Glue\nDrill]\nEnd', 'Screws\n[- Glue\n- Drill]\nEnd'],
    ['numbers', '[- Glue\n- Drill]', '[1. Glue\n2. Drill]'],
    ['numbers', '[Glue\n\nDrill]', '[1. Glue\n\n2. Drill]'],
    ['list', '[1. Glue\n2. Drill]', '[- Glue\n- Drill]'],
    ['list', '[- Glue\n- Drill]', '[Glue\nDrill]'],
    ['list', '  1. Glue|', '  - Glue|'],
    ['list', '|', '- |'],
    ['quote', '- Glue|', '> - Glue|'],
    ['quote', '> - Glue|', '- Glue|'],
  ])('%s: %j', (as, before, after) => {
    expect(apply(before, (now) => block(now, as))).toBe(after);
  });

  it('make a link, and select what is missing', () => {
    // Brackets are part of the text here: written by hand.
    expect(link(read('See [the screw]'))).toEqual({ from: 4, to: 13, insert: '[the screw](https://)', start: 16, end: 24 });
    expect(link(read('[https://example.com]'))).toMatchObject({ insert: '[](https://example.com)', start: 1, end: 1 });
    expect(link(read('|'))).toMatchObject({ insert: '[](https://)', start: 1, end: 1 });
  });

  it.each([
    ['- Glue|', '- Glue\n- |'],
    ['  * Gl|ue', '  * Gl\n  * |ue'],
    ['9. Glue|', '9. Glue\n10. |'],
    ['1) Glue|\n2) Drill', '1) Glue\n2) |\n2) Drill'],
    // An empty item ends the list. What comes next is not part of it.
    ['- Glue\n- |', '- Glue\n\n|'],
    ['Glue|', undefined],
    ['-|', undefined],
    ['- [Glue]', undefined],
  ])('Enter after %j', (before, after) => {
    expect(apply(before, enter)).toBe(after);
  });
});

describe('NoteEditor', () => {
  const text = ref('');
  const page = new DOMWrapper(document.body);
  const field = () => page.get('textarea').element;

  function write(content: string, start: number, end = start) {
    text.value = content;
    const Host = defineComponent({
      components: { NoteEditor },
      setup: () => ({ text }),
      template: '<NoteEditor v-model="text" label="Text" hint="Markdown" maxlength="100" :previewed="false" />',
    });
    mount(Host, { attachTo: document.body });
    field().setSelectionRange(start, end);
  }
  const selected = () => field().value.slice(field().selectionStart, field().selectionEnd);

  it('changes the text, keeps the focus, and shows what it becomes', async () => {
    write('Glue it well', 8, 12);
    await page.get('[aria-label="Bold"]').trigger('click');
    await flushPromises();
    expect(text.value).toBe('Glue it **well**');
    expect(selected()).toBe('well');
    expect(document.activeElement).toBe(field());
    await vi.waitFor(() => expect(page.get('[aria-label="Preview"] strong').text()).toBe('well'));
    // None of them sends the form.
    const kinds = page.findAll('[role="toolbar"] button').map((one) => one.attributes('type'));
    expect(new Set(kinds)).toEqual(new Set(['button']));
    expect(kinds).toHaveLength(7);
  });

  it('listens to the keyboard', async () => {
    write('- Glue', 6);
    await page.get('textarea').trigger('keydown', { key: 'Enter' });
    await flushPromises();
    expect(text.value).toBe('- Glue\n- ');
    await page.get('textarea').trigger('keydown', { key: 'i', ctrlKey: true });
    await flushPromises();
    expect(text.value).toBe('- Glue\n- __');
    // Not for us: other keys, a new line on purpose, or a word being composed.
    for (const other of [{ key: 'b' }, { key: 's', ctrlKey: true }, { key: 'Enter', shiftKey: true }, { key: 'Enter', isComposing: true }]) {
      await page.get('textarea').trigger('keydown', other);
    }
    await flushPromises();
    expect(text.value).toBe('- Glue\n- __');
  });

  it('writes as someone who types, so that it can be undone', async () => {
    const typed: unknown[][] = [];
    document.execCommand = (...all: unknown[]) => {
      typed.push([...all, field().selectionStart, field().selectionEnd]);
      return true;
    };
    try {
      write('**', 1);
      await page.get('[aria-label="Heading"]').trigger('click');
      expect(typed).toEqual([['insertText', false, '# **', 0, 2]]);
    } finally {
      Reflect.deleteProperty(document, 'execCommand');
    }
  });

  it('says where the text will show when there is none', () => {
    write('', 0);
    expect(page.get('[aria-label="Preview"]').text()).toContain('What you write shows here.');
  });
});
