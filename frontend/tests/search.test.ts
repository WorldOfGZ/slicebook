import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import { createMemoryHistory, createRouter } from 'vue-router';

import SearchBox from '@/components/SearchBox.vue';

/** The bar of a page that is still on its way. */
function bar() {
  const page = { template: '<main />' };
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/projects', component: page }, { path: '/search', component: page }],
  });
  const wrapper = mount(SearchBox, { global: { plugins: [router] }, attachTo: document.body });
  const magnifier = wrapper.get('[aria-label="Search"]');
  return {
    field: wrapper.get<HTMLInputElement>('input'),
    unfold: () => magnifier.trigger('click'),
    unfolded: () => magnifier.attributes('aria-expanded') === 'true',
    go: async (path: string) => {
      await router.push(path);
      await flushPromises();
    },
  };
}

describe('the search of the bar', () => {
  it('stays open when the first page comes after it', async () => {
    const { unfold, unfolded, go } = bar();
    await unfold();
    await go('/projects');
    expect(unfolded()).toBe(true);
    // The next page is one that was chosen.
    await go('/search?q=lamp');
    expect(unfolded()).toBe(false);
  });

  it('keeps what was typed before the first page', async () => {
    const { field, unfold, unfolded, go } = bar();
    await unfold();
    await field.setValue('hook');
    await go('/search?q=lamp');
    expect(field.element.value).toBe('hook');
    expect(unfolded()).toBe(true);
  });

  it('has the words of the page of results', async () => {
    const { field, unfold, go } = bar();
    await unfold();
    await go('/search?q=lamp');
    expect(field.element.value).toBe('lamp');
    await go('/projects');
    expect(field.element.value).toBe('');
  });
});
