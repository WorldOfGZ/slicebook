import { config, DOMWrapper, enableAutoUnmount, VueWrapper } from '@vue/test-utils';
import { afterEach, beforeEach, vi } from 'vitest';
import { createI18n } from 'vue-i18n';

import en from '@/locales/en.json';

const i18n = createI18n({
  legacy: false,
  locale: 'en',
  messages: { en },
  // A missing key is a failing test, not a warning.
  missing: (_locale, key) => {
    throw new Error(`missing translation: ${key}`);
  },
});

// A space that holds a number and its unit together reads as any other, as in the tests of e2e/.
for (const { prototype } of [DOMWrapper, VueWrapper]) {
  const { text } = prototype;
  prototype.text = function (this: DOMWrapper<Element>) {
    return text.call(this).replaceAll('\u00a0', ' ');
  };
}

// The pretend browser does not scroll.
window.scrollTo = vi.fn();
Element.prototype.scrollIntoView = vi.fn();
window.matchMedia ??= vi.fn().mockReturnValue({
  matches: false,
  addEventListener() {},
  removeEventListener() {},
});
// Menus follow their button.
window.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
// Nor does it have windows of its own.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
  this.open = true;
};
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
  this.open = false;
};

beforeEach(() => {
  config.global.plugins = [i18n];
});

afterEach(() => {
  localStorage.clear();
  delete document.documentElement.dataset.theme;
  document.body.replaceChildren();
});

// Registered last, so it runs first: components go before the page they are attached to.
enableAutoUnmount(afterEach);
