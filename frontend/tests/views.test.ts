import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { describe, expect, it, vi } from 'vitest';
import { createI18n } from 'vue-i18n';

import ShareApp from '../share/ShareApp.vue';
import shareEn from '../share/locales/en.json';
import App from '@/App.vue';
import { router } from '@/router';
import HomeView from '@/views/HomeView.vue';
import NotFoundView from '@/views/NotFoundView.vue';

function answer(status: number, body: unknown): void {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async () => Response.json(body, { status }));
}

describe('HomeView', () => {
  it('says that the server runs', async () => {
    answer(200, { status: 'ok' });
    const wrapper = mount(HomeView);
    expect(wrapper.get('[role="status"]').text()).toBe('Checking the server');
    await flushPromises();
    expect(wrapper.get('[role="status"]').text()).toBe('Server running');
    expect(wrapper.find('button').exists()).toBe(false);
  });

  it('explains a failure the server reports, then recovers', async () => {
    answer(503, { code: 'unavailable', message: 'x', fields: [] });
    const wrapper = mount(HomeView);
    await flushPromises();
    expect(wrapper.text()).toContain('its database does not respond');
    answer(200, { status: 'ok' });
    await wrapper.get('button').trigger('click');
    await flushPromises();
    expect(wrapper.text()).toContain('Server running');
  });

  it.each([
    ['no answer', () => vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('offline'))],
    ['a page from a proxy', () => answer(502, 'Bad gateway')],
  ])('explains %s', async (_case, arrange) => {
    arrange();
    const wrapper = mount(HomeView);
    await flushPromises();
    expect(wrapper.text()).toContain('The server does not answer');
  });
});

describe('navigation', () => {
  it('shows a way back on an unknown address', async () => {
    answer(200, { status: 'ok' });
    await router.push('/nowhere/at/all');
    const wrapper = mount(App, { global: { plugins: [router, createPinia()] } });
    await flushPromises();
    expect(wrapper.text()).toContain('Page not found');
    expect(wrapper.get('main a').attributes('href')).toBe('/');
  });

  it('keeps the home link out of the button style', () => {
    const wrapper = mount(NotFoundView, { global: { stubs: { RouterLink: RouterLinkStub } } });
    expect(wrapper.getComponent(RouterLinkStub).props('to')).toBe('/');
  });
});

describe('public share page', () => {
  it('says nothing about why a link does not work', () => {
    const i18n = createI18n({ legacy: false, locale: 'en', messages: { en: shareEn } });
    const wrapper = mount(ShareApp, { global: { plugins: [i18n] } });
    expect(wrapper.get('h1').text()).toBe('This link leads nowhere');
    expect(document.title).toBe('This link leads nowhere - Slicebook');
  });
});
