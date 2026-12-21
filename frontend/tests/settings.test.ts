import { DOMWrapper, flushPromises } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';

import { useSession } from '@/stores/session';
import AccountPage from '@/views/settings/AccountPage.vue';
import ActivityPage from '@/views/settings/ActivityPage.vue';
import PeoplePage from '@/views/settings/PeoplePage.vue';
import ServerPage from '@/views/settings/ServerPage.vue';
import SettingsView from '@/views/settings/SettingsView.vue';
import TokensPage from '@/views/settings/TokensPage.vue';
import TwoStepSection from '@/views/settings/TwoStepSection.vue';

import { fail, open, OWNER, serve, signedIn } from './server';

const PASSWORD = 'correct horse battery';
const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');

/** Anything one can search in: a page, a window, a form. */
type Place = Pick<DOMWrapper<Element>, 'findAll'>;
type Form = Pick<DOMWrapper<Element>, 'findAll' | 'trigger'>;

/** Click the button with this text, in the page or in an open window. */
async function click(text: string, where: Place = page): Promise<void> {
  const button = where.findAll('button').find((one) => one.text() === text);
  if (!button) throw new Error(`no button "${text}"`);
  await button.trigger('click');
  await flushPromises();
}

async function submit(form: Form, ...values: string[]): Promise<void> {
  const inputs = form.findAll('input');
  for (const [index, value] of values.entries()) await inputs[index]?.setValue(value);
  await form.trigger('submit');
  await flushPromises();
}

describe('settings menu', () => {
  it('shows an administrator more than a member', async () => {
    const names = async (role: 'admin' | 'member') =>
      (await open(SettingsView, { role })).findAll('nav a').map((link) => link.text());
    expect(await names('admin')).toEqual(['Account', 'API tokens', 'People', 'Server', 'Activity']);
    expect(await names('member')).toEqual(['Account', 'API tokens']);
  });
});

describe('own account', () => {
  it('changes the name', async () => {
    serve({ 'PATCH /me': { ...OWNER, username: 'boss' } });
    const wrapper = await open(AccountPage);
    await submit(wrapper.get('form'), 'boss');
    expect(useSession().account?.username).toBe('boss');
    expect(wrapper.text()).toContain('Saved.');
  });

  it('changes the password, and says why it cannot', async () => {
    serve({ 'POST /me/password': fail(403, 'wrong_password') });
    const wrapper = await open(AccountPage);
    const form = wrapper.get('form:has([autocomplete="current-password"])');
    await submit(form, 'wrong', PASSWORD);
    expect(form.get('[role="alert"]').text()).toBe('This is not your current password.');
    const requests = serve({ 'POST /me/password': undefined });
    await submit(form, 'right');
    expect(requests[0]?.body).toEqual({ current_password: 'right', new_password: PASSWORD });
    expect(wrapper.text()).toContain('Password changed');
    expect(form.get('input').element.value).toBe('');
  });

  it('signs browsers out', async () => {
    const requests = serve({ 'DELETE /me/other-sessions': undefined, 'DELETE /session': undefined });
    const wrapper = await open(AccountPage);
    await click('Sign out everywhere else');
    expect(wrapper.text()).toContain('Your other browsers are signed out');
    await click('Sign out');
    expect(requests).toHaveLength(2);
    expect(useSession().state).toBe('signed_out');
  });

  it('saves the data as a file', async () => {
    serve({ 'GET /me/export': { account: OWNER, tokens: [], activity: [] } });
    const saved: string[] = [];
    URL.createObjectURL = vi.fn(() => 'blob:data');
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function click(
      this: HTMLAnchorElement,
    ) {
      saved.push(this.download);
    });
    await open(AccountPage);
    await click('Download my data');
    expect(saved).toEqual(['slicebook-owner.json']);
  });

  it('deletes the account with the password', async () => {
    const requests = serve({ 'POST /me/delete': undefined });
    await open(AccountPage);
    await click('Delete my account');
    await click('Cancel', dialog());
    await click('Delete my account');
    await submit(dialog().get('form'), PASSWORD);
    expect(requests[0]?.body).toEqual({ password: PASSWORD });
    expect(useSession().state).toBe('signed_out');
  });
});

describe('two-step sign-in', () => {
  const SECRET = 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ';

  it('is turned on with a code, then gives the recovery codes', async () => {
    const requests = serve({
      'POST /me/two-step/secret': { secret: SECRET, address: `otpauth://totp/a?secret=${SECRET}` },
      'POST /me/two-step': { recovery_codes: ['AAAA-BBBB-CCCC', 'DDDD-EEEE-FFFF'] },
      'GET /session': signedIn({ two_step: true, recovery_codes_left: 2 }),
    });
    const wrapper = await open(TwoStepSection);
    await click('Turn on two-step sign-in');
    expect(dialog().get('svg[role="img"] path').attributes('d')).toMatch(/^M\d/);
    expect(dialog().get('a').attributes('href')).toContain('otpauth://');
    await submit(dialog().get('form'), '123456', PASSWORD);
    expect(requests[1]?.body).toEqual({ secret: SECRET, code: '123456', password: PASSWORD });
    expect(dialog().get('textarea').element).toHaveProperty(
      'value',
      'AAAA-BBBB-CCCC\nDDDD-EEEE-FFFF',
    );
    await click('I saved them', dialog());
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(wrapper.text()).toContain('On, 2 recovery codes left');
  });

  it('is turned off with the password', async () => {
    serve({ 'POST /me/two-step/off': fail(403, 'wrong_password') });
    const wrapper = await open(TwoStepSection, { two_step: true });
    await click('Turn off two-step sign-in');
    await submit(dialog().get('form'), 'wrong');
    expect(dialog().get('[role="alert"]').text()).toContain('not your current password');
    serve({ 'POST /me/two-step/off': undefined, 'GET /session': signedIn() });
    await submit(dialog().get('form'), PASSWORD);
    expect(wrapper.text()).toContain('Off');
  });
});

describe('API tokens', () => {
  const TOKENS = [
    {
      id: 't1',
      name: 'backup',
      scope: 'read',
      created_at: '2026-01-01T00:00:00Z',
      expires_at: '2026-02-01T12:00:00Z',
      last_used_at: '2026-01-15T12:00:00Z',
    },
    {
      id: 't2',
      name: 'lasting',
      scope: 'write',
      created_at: '2026-01-01T00:00:00Z',
      expires_at: null,
      last_used_at: null,
    },
  ];

  it('lists them with their rights and their end', async () => {
    serve({ 'GET /me/tokens': TOKENS });
    const text = (await open(TokensPage)).text();
    expect(text).toContain('Read only, expired on Feb 1, 2026, last used on Jan 15, 2026');
    expect(text).toContain('Read and write, no end date, never used');
  });

  it('shows a new one once', async () => {
    const requests = serve({
      'GET /me/tokens': [],
      'POST /me/tokens': { token: TOKENS[0], secret: 'sb_secret' },
    });
    const wrapper = await open(TokensPage, { role: 'member' });
    const [scope, lifetime] = wrapper.findAll('select');
    expect(scope?.findAll('option')).toHaveLength(2);
    await scope?.setValue('write');
    await lifetime?.setValue('never');
    await submit(wrapper.get('form'), 'script');
    expect(requests[1]?.body).toEqual({ name: 'script', scope: 'write', days: null });
    expect(wrapper.get('textarea').element.value).toBe('sb_secret');
  });

  it('revokes one', async () => {
    const requests = serve({ 'GET /me/tokens': TOKENS, 'DELETE /me/tokens/t1': undefined });
    const wrapper = await open(TokensPage);
    await wrapper.get('[aria-label="Revoke backup"]').trigger('click');
    await flushPromises();
    expect(requests.map(({ route }) => route)).toContain('DELETE /me/tokens/t1');
  });
});

describe('people', () => {
  const GUEST = { ...OWNER, id: 'guest-id', username: 'guest', role: 'member', two_step: true };
  const LISTS = { 'GET /users': [OWNER, GUEST], 'GET /links': [] };

  it('invites with a link that only the browser can complete', async () => {
    const invitation = { id: 'l1', purpose: 'invite', role: 'viewer', username: null };
    const reset = { id: 'l2', purpose: 'reset', role: null, username: 'guest' };
    const expires_at = '2026-12-28T18:00:00Z';
    const requests = serve({
      ...LISTS,
      'GET /links': [
        { ...invitation, expires_at },
        { ...reset, expires_at },
      ],
      'POST /links': { link: invitation, path: '/join#s3cret' },
      'DELETE /links/l1': undefined,
    });
    const wrapper = await open(PeoplePage);
    await wrapper.get('select').setValue('viewer');
    await submit(wrapper.get('form'));
    expect(requests.find(({ route }) => route === 'POST /links')?.body).toEqual({ role: 'viewer' });
    expect(wrapper.get('textarea').element.value).toBe(`${window.location.origin}/join#s3cret`);
    expect(wrapper.text()).toContain('Invitation: Viewer');
    expect(wrapper.text()).toContain('New password: guest');
    await click('Revoke', wrapper);
    expect(requests.map(({ route }) => route)).toContain('DELETE /links/l1');
  });

  const manage = async (routes: Record<string, unknown>) => {
    const requests = serve({ ...LISTS, ...routes });
    const wrapper = await open(PeoplePage);
    expect(wrapper.text()).toContain('You');
    await wrapper.get('[aria-label="Manage guest"]').trigger('click');
    await flushPromises();
    return requests;
  };

  it('changes a role', async () => {
    const requests = await manage({ 'PATCH /users/guest-id': GUEST });
    await dialog().get('select').setValue('admin');
    await submit(dialog().get('form'));
    expect(requests.find(({ route }) => route.startsWith('PATCH'))?.body).toEqual({ role: 'admin' });
    expect(page.find('[role="dialog"]').exists()).toBe(false);
  });

  it('keeps the window open to show the reason of a refusal', async () => {
    await manage({ 'PATCH /users/guest-id': fail(409, 'last_admin') });
    await click('Disable account', dialog());
    expect(dialog().text()).toContain('This is the only administrator');
  });

  it('helps someone who is locked out', async () => {
    const requests = await manage({
      'POST /links': { link: {}, path: '/new-password#s3cret' },
      'DELETE /users/guest-id/two-step': undefined,
    });
    await click('Link for a new password', dialog());
    expect(dialog().get('textarea').element).toHaveProperty(
      'value',
      `${window.location.origin}/new-password#s3cret`,
    );
    await click('Turn off two-step sign-in', dialog());
    expect(requests.map(({ route }) => route)).toContain('DELETE /users/guest-id/two-step');
  });

  it('asks before deleting', async () => {
    const requests = await manage({ 'DELETE /users/guest-id': undefined });
    await click('Delete account', dialog());
    expect(dialog().text()).toContain('This cannot be undone');
    await click('Cancel', dialog());
    await click('Delete account', dialog());
    await click('Delete account', dialog());
    expect(requests.map(({ route }) => route)).toContain('DELETE /users/guest-id');
  });
});

describe('server settings', () => {
  const settings = { trusted_proxies: ['172.18.0.1/32'], audit_days: 45 };

  it('saves the proxies as a list', async () => {
    const requests = serve({
      'GET /settings': { settings, seen_address: '192.0.2.7' },
      'PUT /settings': (body: unknown) => body,
    });
    const wrapper = await open(ServerPage);
    expect(wrapper.text()).toContain('sees you as 192.0.2.7');
    expect(wrapper.findAll('option').map((option) => option.text())).toContain('45 days');
    await submit(wrapper.get('form'), '10.0.0.1, 2001:db8::/32 ');
    expect(requests[1]?.body).toEqual({
      trusted_proxies: ['10.0.0.1', '2001:db8::/32'],
      audit_days: 45,
    });
    expect(wrapper.text()).toContain('Saved.');
  });

  it('does not show a form it could not fill', async () => {
    serve({ 'GET /settings': fail(503, 'unavailable') });
    const wrapper = await open(ServerPage);
    expect(wrapper.find('form').exists()).toBe(false);
    expect(wrapper.text()).toContain('its database does not respond');
  });
});

describe('activity', () => {
  it('reads as sentences and loads older entries on demand', async () => {
    const entry = (id: number, more: object) => ({
      id: String(id),
      created_at: '2026-12-21T18:00:00Z',
      action: 'signed_in',
      actor: 'owner',
      target: null,
      detail: null,
      address: null,
      ...more,
    });
    const first = Array.from({ length: 50 }, (_, index) => entry(index, {}));
    first[0] = entry(0, { action: 'role_changed', target: 'guest', detail: 'admin' });
    first[1] = entry(1, { action: 'token_created', detail: 'backup' });
    first[2] = entry(2, { action: 'sign_in_failed', actor: null, address: '192.0.2.7' });
    serve({ 'GET /activity': first });
    const wrapper = await open(ActivityPage);
    const [role, token, refused] = wrapper.findAll('li').map((row) => row.get('.text').text());
    expect(role).toContain('Role changed');
    expect(role).toContain('owner, for guest, administrator');
    expect(token).toContain('owner, backup');
    expect(refused).toContain('Unknown or deleted account, 192.0.2.7');
    serve({ 'GET /activity': [entry(50, {})] });
    await click('Show older entries');
    expect(wrapper.findAll('li')).toHaveLength(51);
    expect(wrapper.text()).not.toContain('Show older entries');
  });
});
