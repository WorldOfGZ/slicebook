import { flushPromises, mount } from '@vue/test-utils';
import { beforeAll, describe, expect, it, vi } from 'vitest';

import { install, installing, keepAwayPage, watchInstall } from '@/install';
import InstallSetting from '@/views/settings/InstallSetting.vue';

const at = (protocol: string, hostname: string) => vi.stubGlobal('location', { protocol, hostname });
const offer = () => {
  const prompt = vi.fn().mockResolvedValue({ outcome: 'dismissed' });
  const event = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), { prompt });
  window.dispatchEvent(event);
  return { prompt, event };
};

// In the order of a visit: what the browser said stays until the page is closed.
describe('Slicebook as an application', () => {
  beforeAll(() => {
    watchInstall();
    return () => vi.unstubAllGlobals();
  });

  it('says where browsers have it, when they offer nothing', async () => {
    at('https:', 'slicebook.example');
    const wrapper = mount(InstallSetting);
    expect(wrapper.text()).toContain('In the menu of the browser');
    expect(wrapper.find('button').exists()).toBe(false);
  });

  it('is offered by the settings, and by nothing else', async () => {
    const wrapper = mount(InstallSetting);
    const { prompt, event } = offer();
    await flushPromises();
    // The browser would show a band of its own.
    expect(event.defaultPrevented).toBe(true);
    expect(prompt).not.toHaveBeenCalled();
    await wrapper.get('button').trigger('click');
    expect(prompt).toHaveBeenCalledOnce();
    // Someone said no: the browser says when it can be asked again.
    expect(wrapper.find('button').exists()).toBe(false);
    await install();
    expect(prompt).toHaveBeenCalledOnce();
  });

  it('is there once installed', async () => {
    const wrapper = mount(InstallSetting);
    offer();
    window.dispatchEvent(new Event('appinstalled'));
    await flushPromises();
    expect(wrapper.text()).toContain('Installed on this device');
    expect(installing.value).toBe('done');
  });
});

describe('what a browser needs', () => {
  it.each([
    ['an iPhone', 'Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X)', 0, 'http:', 'apple'],
    ['an iPad, which says that it is a Mac', 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)', 5, 'https:', 'apple'],
    ['a Mac', 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)', 0, 'https:', 'menu'],
    ['an address without encryption', 'Mozilla/5.0 (Linux; Android 16)', 5, 'http:', 'clear'],
  ])('is said for %s', async (_, userAgent, maxTouchPoints, protocol, expected) => {
    vi.resetModules();
    vi.stubGlobal('navigator', { userAgent, maxTouchPoints });
    at(protocol, 'nas.home');
    const { installing: fresh } = await import('@/install');
    expect(fresh.value).toBe(expected);
    vi.unstubAllGlobals();
  });
});

describe('the offline page', () => {
  it('is kept where the browser allows it', async () => {
    const register = vi.fn().mockResolvedValue({});
    vi.stubGlobal('navigator', { serviceWorker: { register } });
    await keepAwayPage();
    expect(register).toHaveBeenCalledWith('/sw.js', { updateViaCache: 'none' });
    register.mockRejectedValue(new DOMException('', 'SecurityError'));
    await expect(keepAwayPage()).resolves.toBeUndefined();
    // Over plain HTTP, there is no such thing.
    vi.stubGlobal('navigator', {});
    await expect(keepAwayPage()).resolves.toBeUndefined();
    vi.unstubAllGlobals();
  });
});
