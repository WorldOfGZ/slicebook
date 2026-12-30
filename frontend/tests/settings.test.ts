import { DOMWrapper, flushPromises, type VueWrapper } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';

import funding from '../../.github/FUNDING.yml?raw';

import { LINKS } from '@/about';
import { router } from '@/router';
import { useSession } from '@/stores/session';
import AboutPage from '@/views/settings/AboutPage.vue';
import AccountPage from '@/views/settings/AccountPage.vue';
import ActivityPage from '@/views/settings/ActivityPage.vue';
import PeoplePage from '@/views/settings/PeoplePage.vue';
import ServerPage from '@/views/settings/ServerPage.vue';
import SettingsView from '@/views/settings/SettingsView.vue';
import TokensPage from '@/views/settings/TokensPage.vue';
import TwoStepSetting from '@/views/settings/TwoStepSetting.vue';

import { agree, fail, open, OWNER, serve, signedIn } from './server';

const PASSWORD = 'correct horse battery';
const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');

/** Anything one can search in: a page, a window, a form. */
type Place = Pick<DOMWrapper<Element>, 'findAll'>;
type Form = Pick<DOMWrapper<Element>, 'findAll' | 'trigger'>;

/** Click the button with this name, in the page or in an open window. */
async function click(text: string, where: Place = page): Promise<void> {
  const button = where
    .findAll('button')
    .find((one) => (one.attributes('aria-label') ?? one.text()) === text);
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
    expect(await names('admin')).toEqual([
      'Account', 'Public links', 'API tokens', 'People', 'Printers', 'Integrations', 'Import', 'Backup', 'Server', 'Activity', 'Logs', 'About',
    ]);
    expect(await names('member')).toEqual(['Account', 'Public links', 'API tokens', 'About']);
  });
});

describe('about', () => {
  it('leads to the project, and asks nothing by itself', async () => {
    const requests = serve({});
    const wrapper = await open(AboutPage, { role: 'member' });
    const links = wrapper.findAll('a').map((one) => [one.attributes('aria-label'), one.attributes('href')]);
    expect(links).toEqual([
      ['GitHub: Source code', LINKS.source],
      ['Read: Licence', LINKS.license],
      ['Read: Privacy', LINKS.privacy],
      ['GitHub: A problem or an idea', LINKS.issues],
      ['GitHub: Give it a star', LINKS.source],
      ['GitHub Sponsors: Make a donation', LINKS.sponsors],
      ['Ko-fi: Make a donation', LINKS.kofi],
    ]);
    // Those sites do not learn where this instance is.
    for (const link of wrapper.findAll('a')) {
      expect([link.attributes('target'), link.attributes('rel')]).toEqual(['_blank', 'noopener noreferrer']);
    }
    expect(requests).toEqual([]);
    expect(wrapper.text()).not.toContain('Version');
  });

  it('gives the version to administrators, who are the only ones told', async () => {
    const wrapper = await open(AboutPage);
    useSession().version = { installed: '0.4.0', available: null, asked: true, read: null };
    await flushPromises();
    expect(wrapper.text()).toContain('Version0.4.0');
  });

  it('asks for donations where the repository does', () => {
    const accounts = Object.fromEntries([...funding.matchAll(/^(\w+): *(\S+)$/gm)].map(([, site, name]) => [site, name]));
    expect(accounts).toEqual({ github: LINKS.sponsors.split('/').at(-1), ko_fi: LINKS.kofi.split('/').at(-1) });
  });
});

describe('own account', () => {
  it('says who runs the instance, when an administrator said so', async () => {
    const wrapper = await open(AccountPage);
    expect(wrapper.text()).not.toContain('Who runs this instance');
    useSession().contact = 'Kim, kim@example.com';
    await flushPromises();
    expect(wrapper.text()).toContain('Who runs this instanceKim, kim@example.com');
  });

  it('changes the name', async () => {
    serve({ 'PATCH /me': { ...OWNER, username: 'boss' } });
    const wrapper = await open(AccountPage);
    await click('Change: Username');
    expect(dialog().get('input').element.value).toBe('owner');
    await submit(dialog().get('form'), 'boss');
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(useSession().account?.username).toBe('boss');
    expect(wrapper.text()).toContain('boss');
  });

  it('changes the password, and says why it cannot', async () => {
    serve({ 'POST /me/password': fail(403, 'wrong_password') });
    const wrapper = await open(AccountPage);
    await click('Change: Password');
    await submit(dialog().get('form'), 'wrong', PASSWORD);
    expect(dialog().get('[role="alert"]').text()).toBe('This is not your current password.');
    const requests = serve({ 'POST /me/password': undefined });
    await submit(dialog().get('form'), 'right');
    expect(requests[0]?.body).toEqual({ current_password: 'right', new_password: PASSWORD });
    expect(wrapper.text()).toContain('Password changed');
    await click('Change: Password');
    expect(dialog().findAll('input').map((input) => input.element.value)).toEqual(['', '']);
  });

  it('shows the browsers that are signed in, and signs them out', async () => {
    const browser = (id: string, more = {}) => ({
      id, here: false, kept: true, opened_at: '2026-12-01T10:00:00Z', last_used_at: '2026-12-20T10:00:00Z', ...more,
    });
    let all = [browser('phone'), browser('here', { here: true, kept: false }), browser('tablet', { opened_at: '2026-12-05T10:00:00Z' })];
    const requests = serve({
      'GET /me/sessions': () => all,
      'DELETE /me/sessions/phone': () => void (all = all.filter(({ id }) => id !== 'phone')),
      'DELETE /me/other-sessions': fail(503, 'unavailable'),
    });
    const wrapper = await open(AccountPage);
    expect(wrapper.text()).toContain('You are signed out here once Slicebook is closed');
    await click('Show: Signed-in browsers');
    const rows = () => dialog().findAll('li').map((one) => one.text());
    expect(rows()).toHaveLength(3);
    expect(rows()[0]).toContain('This browser');
    expect(rows()[0]).toContain('Until Slicebook is closed');
    expect(rows()[0]).not.toContain('Sign out');
    expect(rows()[1]).toContain('Stays signed in');
    await click('Sign out: Browser signed in on Dec 1, 2026', dialog());
    expect(rows()).toHaveLength(2);
    await click('Sign all others out', dialog());
    expect(dialog().get('[role="alert"]').text()).toContain('its database does not respond');
    serve({ 'GET /me/sessions': all.filter(({ here }) => here), 'DELETE /me/other-sessions': undefined });
    await click('Sign all others out', dialog());
    expect(rows()).toHaveLength(1);
    expect(dialog().text()).not.toContain('Sign all others out');
    expect(requests.map(({ route }) => route)).toContain('DELETE /me/sessions/phone');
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
    await click('Download: My data');
    expect(saved).toEqual(['slicebook-owner.json']);
  });

  it('deletes the account with the password', async () => {
    const requests = serve({ 'POST /me/delete': undefined });
    await open(AccountPage);
    await click('Delete: My account');
    await click('Cancel', dialog());
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    await click('Delete: My account');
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
      'GET /session': signedIn({ two_step: true, recovery_codes_left: 10 }),
    });
    const wrapper = await open(TwoStepSetting);
    await click('Turn on: Two-step sign-in');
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
    expect(wrapper.text()).toContain('On, 10 recovery codes left');
    // Before it is too late, and not after.
    useSession().apply(signedIn({ two_step: true, recovery_codes_left: 2 }));
    await flushPromises();
    expect(wrapper.get('.warning').text()).toBe('On, but only 2 recovery codes left. "Change application" gives new ones.');
  });

  it('is turned off with the password', async () => {
    serve({ 'POST /me/two-step/off': fail(403, 'wrong_password') });
    const wrapper = await open(TwoStepSetting, { two_step: true });
    await click('Turn off: Two-step sign-in');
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
    serve({
      'GET /me/tokens': TOKENS.map((token) => ({ ...token, project_id: token.id === 't1' ? 'p1' : null })),
      'GET /projects': [{ id: 'p1', title: 'Lamp' }],
    });
    const text = (await open(TokensPage)).text();
    expect(text).toContain('Read only, only Lamp, expired on Feb 1, 2026, last used on Jan 15, 2026');
    expect(text).toContain('Read and write, no end date, never used');
  });

  it('shows a new one once', async () => {
    const requests = serve({
      'GET /me/tokens': [],
      'GET /projects': [{ id: 'p1', title: 'Lamp' }],
      'POST /me/tokens': { token: TOKENS[0], secret: 'sb_secret' },
    });
    await open(TokensPage, { role: 'member' });
    await click('New token');
    const [scope, reach, lifetime] = dialog().findAll('select');
    expect(scope?.findAll('option')).toHaveLength(3);
    expect(dialog().text()).not.toContain('Otherwise it waits on the home page.');
    await scope?.setValue('write');
    await reach?.setValue('p1');
    await lifetime?.setValue('never');
    await submit(dialog().get('form'), 'script');
    const asked = requests.find(({ route }) => route === 'POST /me/tokens');
    expect(asked?.body).toEqual({ name: 'script', scope: 'write', days: null, project_id: 'p1' });
    expect(dialog().get('textarea').element.value).toBe('sb_secret');
    await click('I copied it', dialog());
    await click('New token');
    expect(dialog().find('textarea').exists()).toBe(false);
  });

  it('says where a slicer sends its files', async () => {
    const requests = serve({
      'GET /me/tokens': [],
      'GET /projects': [{ id: 'p1', title: 'Lamp' }],
      'POST /me/tokens': { token: TOKENS[0], secret: 'sb_secret' },
    });
    await open(TokensPage, { role: 'member' });
    await click('New token');
    await dialog().get('select').setValue('send');
    expect(dialog().text()).toContain('Otherwise it waits on the home page.');
    await submit(dialog().get('form'), 'OrcaSlicer');
    const asked = requests.find(({ route }) => route === 'POST /me/tokens');
    expect(asked?.body).toEqual({ name: 'OrcaSlicer', scope: 'send', days: 90, project_id: null });
    expect(dialog().text()).toContain('In Host Type, choose Octo/Klipper.');
    // The key is there already.
    expect(dialog().text()).not.toContain('Make the key');
    expect(dialog().findAll('textarea').map((one) => one.element.value)).toEqual([
      `${window.location.origin}/s/send`, 'sb_secret',
    ]);
  });

  it('revokes one', async () => {
    const requests = serve({ 'GET /me/tokens': TOKENS, 'GET /projects': [], 'DELETE /me/tokens/t1': undefined });
    const wrapper = await open(TokensPage);
    const ask = () => wrapper.get('[aria-label="Revoke backup"]').trigger('click');
    await agree(requests, ask, 'What uses it stops working at once.', 'Revoke');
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
    await click('Invite someone');
    await dialog().get('select').setValue('viewer');
    await submit(dialog().get('form'));
    expect(requests.find(({ route }) => route === 'POST /links')?.body).toEqual({ role: 'viewer' });
    expect(dialog().get('textarea').element.value).toBe(`${window.location.origin}/join#s3cret`);
    await click('I copied it', dialog());
    expect(wrapper.text()).toContain('Invitation: Viewer');
    expect(wrapper.text()).toContain('New password: guest');
    await agree(requests, () => click('Revoke', wrapper), 'Invitation: Viewer.', 'Revoke');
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
    await click('Disable account', dialog());
    expect(dialog().text()).toContain('This is the only administrator');
  });

  it('asks before an account is disabled', async () => {
    const requests = await manage({ 'PATCH /users/guest-id': GUEST });
    await agree(requests, () => click('Disable account', dialog()), 'signed out everywhere', 'Disable account');
    expect(requests.find(({ route }) => route.startsWith('PATCH'))?.body).toEqual({ active: false });
  });

  it('enables an account at once', async () => {
    const requests = await manage({ 'GET /users': [OWNER, { ...GUEST, active: false }], 'PATCH /users/guest-id': GUEST });
    await click('Enable account', dialog());
    expect(requests.find(({ route }) => route.startsWith('PATCH'))?.body).toEqual({ active: true });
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
    const ask = () => click('Turn off two-step sign-in', dialog());
    await agree(requests, ask, 'Only its owner can turn two-step sign-in on again.', 'Turn off two-step sign-in');
    expect(requests.map(({ route }) => route)).toContain('DELETE /users/guest-id/two-step');
  });

  it('never shows the link of someone in the window of someone else', async () => {
    const other = { ...GUEST, id: 'other-id', username: 'other', role: 'admin' };
    const slow = Promise.withResolvers<unknown>();
    await manage({ 'GET /users': [OWNER, GUEST, other], 'POST /links': () => slow.promise });
    await click('Link for a new password', dialog());
    await page.get('[aria-label="Manage other"]').trigger('click');
    await flushPromises();
    slow.resolve({ link: {}, path: '/new-password#s3cret' });
    await flushPromises();
    expect(dialog().text()).toContain('other');
    expect(dialog().find('textarea').exists()).toBe(false);
  });

  it('forgets an invitation that was given up before it came', async () => {
    const answers = [Promise.withResolvers<unknown>()];
    const waiting = [...answers];
    serve({ ...LISTS, 'POST /links': () => waiting.shift()?.promise });
    await open(PeoplePage);
    for (const role of ['admin', 'viewer']) {
      await click('Invite someone');
      await dialog().get('select').setValue(role);
      if (role === 'viewer') break;
      await submit(dialog().get('form'));
      await click('Close', dialog());
    }
    answers[0]?.resolve({ link: {}, path: '/join#admin' });
    await flushPromises();
    expect(dialog().find('textarea').exists()).toBe(false);
  });

  it('hands over the data of someone who cannot sign in', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:data');
    URL.revokeObjectURL = vi.fn();
    const names: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      names.push(this.download);
    });
    const requests = await manage({
      'GET /users': [OWNER, { ...GUEST, active: false }],
      'POST /users/guest-id/export': { account: GUEST },
    });
    await click('Download their data', dialog());
    expect(requests.map(({ route }) => route)).toContain('POST /users/guest-id/export');
    expect(names).toEqual(['slicebook-guest.json']);
    expect(page.find('[role="dialog"]').exists()).toBe(true);
  });

  it('leaves the data of the others to them', async () => {
    await manage({});
    expect(dialog().text()).not.toContain('Download their data');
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
  const UPDATES = { enabled: null, checked_at: null, problem: null, installed: '1.0.0', available: null, page: null, releases: [], notes: [] };
  const settings = { trusted_proxies: ['172.18.0.1/32'], audit_days: 45, trash_days: 14, print_journal: true, max_upload_mb: 500, public_address: null, public_sharing: null, contact: '' };

  const DISKS = {
    data: { used: 1_200_000_000, free: 45_000_000_000, total: 120_000_000_000, low: false },
    library: { used: 38_000_000_000, free: 1_200_000_000_000, total: 4_000_000_000_000, low: false },
    same_disk: false,
  };

  /** A server that keeps what it is told. */
  const server = (disks: unknown = DISKS) => {
    let kept: unknown = settings;
    return serve({
      'GET /settings': () => ({ settings: kept, seen_address: '192.0.2.7' }),
      'GET /settings/storage': disks,
      'GET /updates': UPDATES,
      'PUT /settings': (body: unknown) => (kept = body),
      'GET /session': signedIn(),
    });
  };

  it('allows public sharing in a window that says what it means, and stops it at once', async () => {
    const requests = server();
    const wrapper = await open(ServerPage);
    const sent = () => requests.filter(({ route }) => route === 'PUT /settings').map(({ body }) => body);
    expect(wrapper.text()).toContain('Not allowed yet: nobody can create a public link');
    await click('Allow: Public sharing');
    expect(dialog().get('h2').text()).toBe('Allow public sharing');
    expect(dialog().text()).toContain('You answer for what is published here.');
    expect(dialog().text()).toContain('Shown on public pages, on invitations and in every account.');
    expect(sent()).toEqual([]);
    await submit(dialog().get('form'), ' Kim, kim@example.com ');
    const allowed = { ...settings, public_sharing: true, contact: 'Kim, kim@example.com' };
    expect(sent()).toEqual([allowed]);
    expect(requests.map(({ route }) => route)).toContain('GET /session');
    expect(wrapper.text()).toContain('the owner of a project can create a public link');
    expect(wrapper.text()).toContain('Kim, kim@example.com');
    // Another setting changes neither of them.
    await click('Change: Largest file accepted');
    await submit(dialog().get('form'), '2000');
    expect(sent().at(-1)).toEqual({ ...allowed, max_upload_mb: 2000 });
    await click('Stop: Public sharing');
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(sent().at(-1)).toEqual({ ...allowed, max_upload_mb: 2000, public_sharing: false });
    expect(wrapper.text()).toContain('Stopped: no public link works');
    // Who to contact changes nothing of it.
    await click('Change: Who to contact');
    await submit(dialog().get('form'), '');
    expect(sent().at(-1)).toMatchObject({ public_sharing: false, contact: '' });
    expect(wrapper.text()).toContain('Nobody named');
  });

  it('opens that window for who comes from a button that shares', async () => {
    server();
    await router.push('/settings/server?allow=sharing');
    await open(ServerPage);
    await vi.waitFor(() => expect(router.currentRoute.value.query).toEqual({}));
    expect(dialog().get('h2').text()).toBe('Allow public sharing');
    // Going back does not open it again.
    expect(router.currentRoute.value.path).toBe('/settings/server');
  });

  it('saves the proxies as a list', async () => {
    const requests = server();
    const wrapper = await open(ServerPage);
    expect(wrapper.text()).toContain('172.18.0.1/32');
    await click('Change: Trusted proxies');
    expect(dialog().text()).toContain('sees you as 192.0.2.7');
    await submit(dialog().get('form'), '10.0.0.1, 2001:db8::/32 ');
    expect(requests.find(({ route }) => route === 'PUT /settings')?.body).toEqual({
      trusted_proxies: ['10.0.0.1', '2001:db8::/32'],
      public_address: null,
      public_sharing: null,
      contact: '',
      audit_days: 45,
      trash_days: 14,
      print_journal: true,
      max_upload_mb: 500,
    });
    expect(page.find('[role="dialog"]').exists()).toBe(false);
    expect(wrapper.text()).toContain('10.0.0.1, 2001:db8::/32');
  });

  it('keeps the address that visitors use', async () => {
    const requests = server();
    const wrapper = await open(ServerPage);
    expect(wrapper.text()).toContain('None. Public links use the address of the page.');
    await click('Change: Public address');
    await submit(dialog().get('form'), ' https://prints.example.com/ ');
    expect(requests.find(({ route }) => route === 'PUT /settings')?.body).toEqual({ ...settings, public_address: 'https://prints.example.com' });
    expect(wrapper.text()).toContain('https://prints.example.com');
    await click('Change: Public address');
    await submit(dialog().get('form'), '');
    expect(wrapper.text()).toContain('None. Public links');
  });

  it('changes the life of the log and leaves the proxies alone', async () => {
    const requests = server();
    const wrapper = await open(ServerPage);
    await click('Change: Life of the activity log');
    expect(dialog().findAll('option').map((option) => option.text())).toContain('45 days');
    await dialog().get('select').setValue('90');
    expect(dialog().text()).not.toContain('erased for good');
    await dialog().get('select').setValue('30');
    expect(dialog().text()).toContain('what is older than 30 days is erased for good');
    await submit(dialog().get('form'));
    expect(requests.find(({ route }) => route === 'PUT /settings')?.body).toEqual({ ...settings, audit_days: 30 });
    expect(wrapper.text()).toContain('30 days');
  });

  it('leaves what someone else changed since the page was opened', async () => {
    let kept: unknown = { ...settings, public_sharing: true };
    const requests = serve({
      'GET /settings': () => ({ settings: kept, seen_address: '192.0.2.7' }),
      'GET /settings/storage': DISKS,
      'GET /updates': UPDATES,
      'PUT /settings': (body: unknown) => (kept = body),
      'GET /session': signedIn(),
    });
    const wrapper = await open(ServerPage);
    // Another administrator stops every public link, and names a new proxy.
    const now = { ...settings, public_sharing: false, trusted_proxies: ['10.9.8.7'] };
    kept = now;
    await click('Change: Largest file accepted');
    await submit(dialog().get('form'), '2000');
    expect(requests.find(({ route }) => route === 'PUT /settings')?.body).toEqual({ ...now, max_upload_mb: 2000 });
    expect(wrapper.text()).toContain('Stopped: no public link works');
  });

  it('changes the life of the trash', async () => {
    const requests = server();
    await open(ServerPage);
    await click('Change: Life of the trash');
    const lives = dialog().findAll('option').map((option) => option.text());
    expect(lives).toEqual(['7 days', '14 days', '30 days', '90 days']);
    expect(dialog().text()).not.toContain('erased for good');
    await dialog().get('select').setValue('7');
    expect(dialog().text()).toContain('what was deleted more than 7 days ago is erased for good');
    await submit(dialog().get('form'));
    expect(requests.find(({ route }) => route === 'PUT /settings')?.body).toEqual({ ...settings, trash_days: 7 });
  });

  /** What the page says of the two folders. */
  const folders = (wrapper: VueWrapper) =>
    ['Data', 'Library'].map((name) => {
      const row = wrapper.findAll('.setting').find((one) => one.get('h3').text() === name);
      return row?.get('.value').text();
    });

  it('says what Slicebook takes, and what is left', async () => {
    server();
    expect(folders(await open(ServerPage))).toEqual([
      '1.2 GB taken, 45 GB left of 120 GB',
      '38 GB taken, 1.2 TB left of 4 TB',
    ]);
  });

  it('says once what is left on a disk that both share, and that it fills up', async () => {
    const full = { free: 4_000_000_000, total: 120_000_000_000, low: true };
    server({ data: { used: 1_200_000_000, ...full }, library: { used: 38_000_000_000, ...full }, same_disk: true });
    expect(folders(await open(ServerPage))).toEqual([
      '1.2 GB taken, 4 GB left of 120 GB This disk is nearly full. The next files may be refused.',
      '38 GB taken, on the same disk as the data',
    ]);
  });

  it('does not wait for a disk that does not answer', async () => {
    const away = { ...DISKS, library: { used: 38_000_000_000, free: null, total: null, low: false } };
    let answer: (disks: unknown) => void = () => undefined;
    server(() => new Promise((resolve) => (answer = resolve)));
    const wrapper = await open(ServerPage);
    expect(wrapper.text()).toContain('172.18.0.1/32');
    expect(folders(wrapper)).toEqual(['Being worked out', 'Being worked out']);
    answer(away);
    await flushPromises();
    expect(folders(wrapper)[1]).toBe('38 GB taken. The disk does not answer.');
  });

  it('goes on without the disks', async () => {
    server(fail(503, 'unavailable'));
    const wrapper = await open(ServerPage);
    expect(folders(wrapper)).toEqual(['', '']);
    expect(wrapper.text()).toContain('172.18.0.1/32');
    expect(wrapper.findAll('.setting [role="alert"]')).toHaveLength(2);
  });

  it('changes the largest file accepted', async () => {
    const requests = server();
    const wrapper = await open(ServerPage);
    expect(wrapper.text()).toContain('500 MB');
    await click('Change: Largest file accepted');
    await submit(dialog().get('form'), '2000');
    expect(requests.find(({ route }) => route === 'PUT /settings')?.body).toEqual({ ...settings, max_upload_mb: 2000 });
    expect(wrapper.text()).toContain('2000 MB');
  });

  it('keeps what was typed when the server refuses it', async () => {
    serve({
      'GET /settings': { settings, seen_address: null },
      'GET /settings/storage': DISKS,
      'GET /updates': UPDATES,
      'PUT /settings': fail(422, 'invalid_request'),
    });
    await open(ServerPage);
    await click('Change: Trusted proxies');
    await submit(dialog().get('form'), 'nonsense');
    expect(dialog().get('[role="alert"]').text()).toContain('not valid');
    expect(dialog().get('input').element.value).toBe('nonsense');
  });

  it('does not show settings it could not read', async () => {
    serve({ 'GET /settings': fail(503, 'unavailable'), 'GET /settings/storage': DISKS, 'GET /updates': UPDATES });
    const wrapper = await open(ServerPage);
    expect(wrapper.find('button').exists()).toBe(false);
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
