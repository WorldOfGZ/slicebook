import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { router } from '@/router';
import { useSession } from '@/stores/session';
import JoinView from '@/views/JoinView.vue';
import NewPasswordView from '@/views/NewPasswordView.vue';
import SetupView from '@/views/SetupView.vue';
import SignInView from '@/views/SignInView.vue';

import { fail, serve, signedIn } from './server';

const PASSWORD = 'correct horse battery';

/** Fill the fields of the page in order, then send the form. */
async function fill(wrapper: VueWrapper, ...values: string[]): Promise<void> {
  const inputs = wrapper.findAll('input:not([readonly])');
  for (const [index, value] of values.entries()) await inputs[index]?.setValue(value);
  await wrapper.get('form').trigger('submit');
  await flushPromises();
}

const show = (page: typeof SetupView) => mount(page as never, { global: { plugins: [router] } });

beforeEach(async () => {
  setActivePinia(createPinia());
  serve({ 'GET /session': { state: 'signed_out' } });
  await router.push('/join');
});

describe('first account', () => {
  it('signs in at once', async () => {
    const requests = serve({ 'POST /setup': signedIn() });
    await fill(show(SetupView), 'ABCD-EFGH-JKMN', 'owner', PASSWORD);
    expect(requests[0]?.body).toEqual({
      code: 'ABCD-EFGH-JKMN',
      username: 'owner',
      password: PASSWORD,
    });
    expect(useSession().account?.username).toBe('owner');
    expect(router.currentRoute.value.path).toBe('/');
  });

  it('says where the code is, and when it is wrong', async () => {
    serve({ 'POST /setup': fail(403, 'wrong_setup_code') });
    const wrapper = show(SetupView);
    expect(wrapper.get('details textarea').element).toHaveProperty(
      'value',
      'docker exec slicebook python -m slicebook setup-code',
    );
    await fill(wrapper, 'WRONG', 'owner', PASSWORD);
    expect(wrapper.get('[role="alert"]').text()).toContain('not the setup code');
  });
});

describe('signing in', () => {
  it('comes back to the page that was asked for', async () => {
    await router.push('/sign-in?next=/settings/tokens');
    serve({ 'POST /session': signedIn() });
    await fill(show(SignInView), 'owner', PASSWORD);
    // The page is only fetched when it is opened, which takes a while on a busy machine.
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/settings/tokens'), 4000);
  });

  it.each(['https://example.com', '//example.com'])('never leaves for %s', async (next) => {
    await router.push({ path: '/sign-in', query: { next } });
    serve({ 'POST /session': signedIn() });
    await fill(show(SignInView), 'owner', PASSWORD);
    expect(router.currentRoute.value.path).toBe('/');
  });

  it('asks for the two-step code only when it is needed', async () => {
    const requests = serve({
      'POST /session': (body: { code: string | null }) =>
        body.code ? signedIn() : fail(401, 'code_required'),
    });
    const wrapper = show(SignInView);
    await wrapper.get('[role="switch"]').trigger('click');
    expect(wrapper.text()).toContain('Not for a computer that others use');
    await fill(wrapper, 'owner', PASSWORD);
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
    expect(wrapper.get('label').text()).toBe('Two-step code');
    await fill(wrapper, '123456');
    expect(requests.at(-1)?.body).toEqual({ username: 'owner', password: PASSWORD, code: '123456', stay: true });
  });

  it('says how to get back in without the password, or without the phone', async () => {
    serve({ 'POST /session': fail(401, 'code_required') });
    const wrapper = show(SignInView);
    const help = () => ({ about: wrapper.get('summary').text(), command: wrapper.get('details textarea').element });
    expect(help().about).toBe('Forgotten password?');
    expect(help().command).toHaveProperty('value', 'docker exec slicebook python -m slicebook new-password');
    await fill(wrapper, 'owner', PASSWORD);
    expect(help().about).toBe('Lost phone?');
    expect(wrapper.get('details').text()).toContain('recovery codes');
    expect(help().command).toHaveProperty('value', 'docker exec slicebook python -m slicebook two-step-off');
  });

  it('lets one go back from the code', async () => {
    serve({ 'POST /session': fail(401, 'code_required') });
    const wrapper = show(SignInView);
    await fill(wrapper, 'owner', PASSWORD);
    await wrapper.findAll('button').find((one) => one.text() === 'Back')?.trigger('click');
    expect(wrapper.get('label').text()).toBe('Username');
  });

  it('can show the password', async () => {
    const wrapper = show(SignInView);
    const input = wrapper.findAll('input')[1];
    expect(input?.attributes('type')).toBe('password');
    await wrapper.get('[aria-pressed]').trigger('click');
    expect(input?.attributes('type')).toBe('text');
  });
});

describe('one-time links', () => {
  const openLink = async (path: string, page: typeof SetupView) => {
    window.history.replaceState(null, '', path);
    const wrapper = show(page);
    await flushPromises();
    return wrapper;
  };

  it('creates an account from an invitation', async () => {
    const requests = serve({
      'POST /links/read': { purpose: 'invite', username: null, contact: '', audit_days: 90 },
      'POST /links/join': signedIn({ username: 'guest', role: 'member' }),
    });
    const wrapper = await openLink('/join#s3cret', JoinView);
    // Before there is an account.
    expect(wrapper.text()).toContain('the IP address of your sign-ins for 90 days');
    expect(wrapper.text()).toContain('The administrators see every project.');
    expect(wrapper.text()).not.toContain('Who runs this instance');
    await fill(wrapper, 'guest', PASSWORD);
    expect(requests[1]?.body).toEqual({ secret: 's3cret', username: 'guest', password: PASSWORD });
    expect(useSession().account?.username).toBe('guest');
  });

  it('says who invites, when they gave a way to reach them', async () => {
    serve({ 'POST /links/read': { purpose: 'invite', username: null, contact: 'Kim, kim@example.com', audit_days: 30 } });
    const wrapper = await openLink('/join#s3cret', JoinView);
    expect(wrapper.text()).toContain('Who runs this instance: Kim, kim@example.com');
  });

  it('chooses a new password, then asks to sign in', async () => {
    const requests = serve({
      'POST /links/read': { purpose: 'reset', username: 'guest' },
      'POST /links/password': undefined,
      'GET /session': { state: 'signed_out' },
    });
    const wrapper = await openLink('/new-password#s3cret', NewPasswordView);
    expect(wrapper.text()).toContain('For the account guest');
    await fill(wrapper, PASSWORD);
    expect(requests[1]?.body).toEqual({ secret: 's3cret', password: PASSWORD });
    expect(router.currentRoute.value.fullPath).toBe('/sign-in?changed=');
    expect(show(SignInView).text()).toContain('Your new password is saved');
  });

  it.each([
    ['a link that expired', fail(404, 'link_unknown')],
    ['a link for something else', { purpose: 'reset', username: 'guest' }],
  ])('explains %s before the form', async (_case, answer) => {
    serve({ 'POST /links/read': answer });
    const wrapper = await openLink('/join#s3cret', JoinView);
    expect(wrapper.text()).toContain('This link does not work');
    expect(wrapper.find('form').exists()).toBe(false);
  });
});

it('asks nothing of the server by itself', () => {
  const fetch = vi.spyOn(globalThis, 'fetch');
  show(SignInView);
  expect(fetch).not.toHaveBeenCalled();
});
