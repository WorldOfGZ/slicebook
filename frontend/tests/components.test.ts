import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import { nextTick } from 'vue';

import HelpTip from '@/components/HelpTip.vue';
import NewPasswordField from '@/components/NewPasswordField.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiField from '@/components/UiField.vue';
import UiPicker, { type Choice } from '@/components/UiPicker.vue';
import UiSwitch from '@/components/UiSwitch.vue';
import UiTags from '@/components/UiTags.vue';
import * as strength from '@/strength';

const page = new DOMWrapper(document.body);

describe('UiButton', () => {
  it('does not submit forms unless asked to', () => {
    expect(mount(UiButton).attributes('type')).toBe('button');
  });

  it('ignores clicks while busy but keeps the focus', async () => {
    const wrapper = mount(UiButton, { props: { busy: true } });
    await wrapper.trigger('click');
    expect(wrapper.emitted('click')).toBeUndefined();
    expect(wrapper.attributes('aria-disabled')).toBe('true');
    expect(wrapper.attributes('disabled')).toBeUndefined();
    await wrapper.setProps({ busy: false });
    await wrapper.trigger('click');
    expect(wrapper.emitted('click')).toHaveLength(1);
  });
});

describe('UiField', () => {
  it('ties the label, the hint and the error to the input', () => {
    const wrapper = mount(UiField, {
      props: { label: 'Name', hint: 'Shown to all', error: 'Required' },
      attrs: { type: 'text', autocomplete: 'off' },
    });
    const input = wrapper.get('input');
    expect(wrapper.get('label').attributes('for')).toBe(input.attributes('id'));
    const described = input.attributes('aria-describedby')?.split(' ') ?? [];
    expect(described.map((id) => wrapper.get(`[id="${id}"]`).text())).toEqual([
      'Required',
      'Shown to all',
    ]);
    expect(input.attributes('aria-invalid')).toBe('true');
    expect(input.attributes('autocomplete')).toBe('off');
  });

  it('updates its value', async () => {
    const wrapper = mount(UiField, { props: { label: 'Name' } });
    await wrapper.get('input').setValue('Bracket');
    expect(wrapper.emitted('update:modelValue')).toEqual([['Bracket']]);
    expect(wrapper.get('input').attributes('aria-describedby')).toBeUndefined();
  });
});

describe('UiPicker', () => {
  const choices = (count: number): Choice[] =>
    Array.from({ length: count }, (_, at) => ({ value: String(at), label: `Spool ${at}`, painted: { color: '#1d1f21' }, words: `Spool ${at}` }));
  const show = async (count: number, value = '1') => {
    const wrapper = mount(UiPicker, {
      props: { modelValue: value, label: 'Spool', choices: choices(count), search: 'Find', hint: 'Colour', empty: 'None' },
      attachTo: document.body,
    });
    await wrapper.get('button').trigger('click');
    await flushPromises();
    return wrapper;
  };

  it('is named by its label and by what is chosen', async () => {
    const wrapper = await show(3);
    const ids = wrapper.get('button').attributes('aria-labelledby')?.split(' ') ?? [];
    expect(ids.map((id) => page.get(`[id="${id}"]`).text())).toEqual(['Spool', 'Spool 1']);
    expect(page.findAll('[aria-selected="true"]').map((one) => one.text())).toEqual(['Spool 1']);
    // The list keeps the name of the field, and not the one of what was chosen.
    const named = page.get('[role="dialog"]').attributes('aria-labelledby');
    expect(page.get(`[id="${named}"]`).attributes('aria-label')).toBe('Spool');
  });

  it('only searches when there is much to look at', async () => {
    await show(6);
    expect(page.findAll('[role="option"]')).toHaveLength(6);
    expect(page.find('input').exists()).toBe(false);
  });

  it('gives what is chosen, closes, and forgets what was searched', async () => {
    const wrapper = await show(9);
    await page.get('input').setValue('spool 7');
    await flushPromises();
    expect(page.findAll('[role="option"]')).toHaveLength(1);
    await page.get('[role="option"]').trigger('click');
    await flushPromises();
    expect(wrapper.emitted('update:modelValue')).toEqual([['7']]);
    expect(page.find('[role="listbox"]').exists()).toBe(false);
    await wrapper.get('button').trigger('click');
    await flushPromises();
    expect(page.findAll('[role="option"]')).toHaveLength(9);
  });

  it('does not bring the keyboard of a phone over the list', async () => {
    vi.spyOn(window, 'matchMedia').mockReturnValue({ matches: true } as MediaQueryList);
    await show(9);
    await vi.waitFor(() => expect(document.activeElement?.className).toContain('panel'));
  });
});

describe('NewPasswordField', () => {
  const show = () => mount(NewPasswordField, {
    props: { label: 'Password', username: 'camille', modelValue: '' },
  });
  async function type(wrapper: ReturnType<typeof show>, modelValue: string): Promise<string> {
    await wrapper.setProps({ modelValue });
    return wrapper.get('[role="status"]').text();
  }

  it('says how strong the password is, from real lists', async () => {
    const wrapper = show();
    expect(wrapper.get('[role="status"]').text()).toBe('');
    expect(await type(wrapper, 'k7Rm2pX')).toContain('Too short');
    await type(wrapper, 'password');
    // The lists are fetched now, which takes a while on a busy machine.
    await vi.waitFor(() => expect(wrapper.find('.weak').exists()).toBe(true), 4000);
    // A digit and a symbol do not save a common password, nor one made from the username.
    expect(await type(wrapper, 'Azerty123!')).toContain('Weak');
    expect(await type(wrapper, 'Camille2026')).toContain('Weak');
    expect(await type(wrapper, 'k7Rm2pXw')).toContain('Medium');
    expect(wrapper.findAll('.filled')).toHaveLength(2);
    expect(await type(wrapper, 'correct horse battery')).toContain('Strong');
    expect(wrapper.findAll('.filled')).toHaveLength(3);
  });

  it('knows the common words of French', async () => {
    const estimate = await strength.loadEstimate('fr');
    expect(estimate('maison bleue', [])).toBe('medium');
    expect(estimate('cheval pile agrafe', [])).toBe('strong');
  });

  it('gives no advice when the lists cannot be fetched', async () => {
    vi.spyOn(strength, 'loadEstimate').mockRejectedValue(new Error('offline'));
    const wrapper = show();
    await type(wrapper, 'password');
    await flushPromises();
    expect(wrapper.get('[role="status"]').text()).toBe('');
    expect(wrapper.find('.filled').exists()).toBe(false);
  });
});

describe('UiTags', () => {
  const render = (more = {}, attachTo: HTMLElement = document.body) => {
    const wrapper = mount(UiTags, {
      attachTo,
      props: {
        label: 'Tags',
        modelValue: ['camera'],
        'onUpdate:modelValue': (modelValue: string[]) => wrapper.setProps({ modelValue }),
        ...more,
      },
    });
    const type = async (text: string, key?: string) => {
      const input = wrapper.get('input');
      await input.setValue(text);
      if (key) await input.trigger('keydown', { key });
    };
    return { wrapper, type, tags: () => wrapper.props('modelValue') };
  };

  it('adds a word with Enter or a comma', async () => {
    const { wrapper, type, tags } = render();
    await type('  Black  PETG', 'Enter');
    expect(tags()).toEqual(['camera', 'black petg']);
    expect(wrapper.get('input').element.value).toBe('');
    expect(wrapper.get('[role="status"]').text()).toBe('black petg added');
    await type('lamp, camera,');
    expect(tags()).toEqual(['camera', 'black petg', 'lamp']);
  });

  it('adds the last word once the tap that leaves the field is over', async () => {
    vi.useFakeTimers();
    const { wrapper, type, tags } = render();
    await type('gift');
    await wrapper.get('input').trigger('blur');
    // Adding it now would move the button that is being pressed.
    expect(tags()).toEqual(['camera']);
    await vi.advanceTimersByTimeAsync(300);
    expect(tags()).toEqual(['camera', 'gift']);
    // Someone who comes back is not done with the word.
    await type('la');
    await wrapper.get('input').trigger('blur');
    await wrapper.get('input').trigger('focus');
    await vi.advanceTimersByTimeAsync(300);
    expect(tags()).toEqual(['camera', 'gift']);
    vi.useRealTimers();
  });

  it('gives the last word to the form that is sent', async () => {
    const form = document.body.appendChild(document.createElement('form'));
    const { wrapper, type, tags } = render({}, form);
    await type('gift');
    document.body.appendChild(document.createElement('form')).dispatchEvent(new Event('submit'));
    expect(tags()).toEqual(['camera']);
    form.dispatchEvent(new Event('submit'));
    // At once: the form reads its fields in the same event.
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([['camera', 'gift']]);
    wrapper.unmount();
  });

  it('sends the form with Enter once nothing is being typed', async () => {
    const { wrapper } = render();
    const enter = async () => {
      const event = new KeyboardEvent('keydown', { key: 'Enter', cancelable: true });
      wrapper.get('input').element.dispatchEvent(event);
      await nextTick();
      return event.defaultPrevented;
    };
    await wrapper.get('input').setValue('lamp');
    expect(await enter()).toBe(true);
    expect(await enter()).toBe(false);
  });

  it('removes one word, or the last one with Backspace', async () => {
    const { wrapper, type, tags } = render({ modelValue: ['camera', 'petg', 'lamp'] });
    await wrapper.get('[aria-label="Remove petg"]').trigger('click');
    expect(tags()).toEqual(['camera', 'lamp']);
    expect(document.activeElement).toBe(wrapper.get('input').element);
    await type('x', 'Backspace');
    expect(tags()).toEqual(['camera', 'lamp']);
    await type('', 'Backspace');
    expect(tags()).toEqual(['camera']);
  });

  it('offers the words used elsewhere', async () => {
    const { wrapper, type, tags } = render({ known: ['petg', 'camera', 'lamp', 'desk lamp'], max: 3 });
    const offers = () => wrapper.findAll('.offer').map((one) => one.text());
    expect(offers()).toEqual(['petg', 'lamp', 'desk lamp']);
    await type('LAM');
    expect(offers()).toEqual(['lamp', 'desk lamp']);
    await wrapper.findAll('.offer')[1]?.trigger('click');
    // Without the letters typed to find it.
    expect(tags()).toEqual(['camera', 'desk lamp']);
    await type('a, b, c,');
    expect(tags()).toEqual(['camera', 'desk lamp', 'a']);
    expect(offers()).toEqual([]);
  });
});

describe('UiSwitch', () => {
  it('toggles and exposes its state', async () => {
    const wrapper = mount(UiSwitch, { props: { label: 'Journal' } });
    const control = wrapper.get('[role="switch"]');
    expect(control.attributes('aria-checked')).toBe('false');
    await control.trigger('click');
    expect(control.attributes('aria-checked')).toBe('true');
  });
});

describe('UiEmpty', () => {
  it('leaves out the actions when there are none', () => {
    const props = { title: 'No file', text: 'Add one.' };
    expect(mount(UiEmpty, { props }).find('.actions').exists()).toBe(false);
    expect(mount(UiEmpty, { props, slots: { default: 'Add' } }).get('.actions').text()).toBe('Add');
  });
});

describe('UiDialog', () => {
  it('is named, described, and closes', async () => {
    const wrapper = mount(UiDialog, {
      props: { open: true, title: 'Delete?', text: 'For good.' },
      slots: { actions: 'Buttons' },
      attachTo: document.body,
    });
    await nextTick();
    const dialog = page.get('[role="dialog"]');
    const textOf = (id?: string) => page.get(`[id="${id}"]`).text();
    expect(textOf(dialog.attributes('aria-labelledby'))).toBe('Delete?');
    expect(textOf(dialog.attributes('aria-describedby'))).toBe('For good.');
    await page.get('[aria-label="Close"]').trigger('click');
    expect(wrapper.emitted('update:open')).toEqual([[false]]);
  });

  it.each([
    ['something to read', 'Words', undefined, true],
    ['a form', '<form><input /></form>', undefined, false],
    ['a form that lost nothing', '<form><input /></form>', false, true],
    ['words worth keeping', 'Words', true, false],
  ])('with %s: a click next to it', async (_, content, kept, closes) => {
    const clock = vi.spyOn(performance, 'now').mockReturnValue(1000);
    const wrapper = mount(UiDialog, {
      props: { open: true, title: 'Window', kept },
      slots: { default: content },
      attachTo: document.body,
    });
    const told = vi.fn();
    document.addEventListener('pointerdown', told, { once: true });
    // It only listens once the click that opened it is over, and answers a little later.
    const later = () => new Promise((resolve) => setTimeout(resolve, 40));
    const click = () => page.get('.overlay').trigger('pointerdown', { pointerType: 'mouse' });
    const closed = () => expect(wrapper.emitted('update:open')?.[0]).toEqual([false]);
    await later();
    // The second click of the one that opened it.
    clock.mockReturnValue(1300);
    await click();
    await later();
    expect(told).toHaveBeenCalled();
    expect(wrapper.emitted('update:open')).toBeUndefined();
    clock.mockReturnValue(1600);
    await click();
    await later();
    // On a busy computer, neither may have happened yet: click again until it answers.
    if (closes) {
      await vi.waitFor(async () => {
        if (!wrapper.emitted('update:open')) await click();
        closed();
      });
      return;
    }
    expect(wrapper.emitted('update:open')).toBeUndefined();
    // The keyboard is always obeyed.
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await vi.waitFor(closed);
  });
});

describe('HelpTip', () => {
  const text = 'Automatic follows the setting';
  const mountTip = () =>
    mount(HelpTip, { props: { topic: 'theme', subject: 'Theme' }, attachTo: document.body });
  // The panel is loaded on first use, hence the waiting.
  const shown = () => vi.waitFor(() => expect(page.text()).toContain(text));
  const hidden = () => vi.waitFor(() => expect(page.text()).not.toContain(text));
  // jsdom has no pointer events of its own kind: a mouse event with the type is enough here.
  const pointer = (name: string, pointerType: string) =>
    Object.assign(new MouseEvent(name), { pointerType });

  it('opens on hover with a mouse and closes on leaving', async () => {
    const button = mountTip().get('button');
    expect(button.attributes('aria-label')).toBe('Help: Theme');
    button.element.dispatchEvent(pointer('pointerenter', 'mouse'));
    await shown();
    button.element.dispatchEvent(pointer('pointerleave', 'mouse'));
    await hidden();
  });

  it('opens on tap, not on the hover a touch screen simulates', async () => {
    const button = mountTip().get('button');
    button.element.dispatchEvent(pointer('pointerenter', 'touch'));
    await flushPromises();
    await hidden();
    await button.trigger('click');
    await shown();
    await button.trigger('click');
    await hidden();
  });

  it('stays open after a click when the mouse leaves', async () => {
    const button = mountTip().get('button');
    button.element.dispatchEvent(pointer('pointerenter', 'mouse'));
    await shown();
    await button.trigger('click');
    button.element.dispatchEvent(pointer('pointerleave', 'mouse'));
    await flushPromises();
    await shown();
  });

  it('closes with Escape, even while the mouse is still over it', async () => {
    const button = mountTip().get('button');
    button.element.dispatchEvent(pointer('pointerenter', 'mouse'));
    await shown();
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await hidden();
  });
});
