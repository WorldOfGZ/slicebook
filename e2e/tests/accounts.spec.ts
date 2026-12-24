import { execFileSync } from 'node:child_process';

import { expect, join, OWNER, OWNER_STATE, readLink, signIn, test, totp } from './fixtures';

const PASSWORD = 'a password for the tests';

test('signing in opens the page that was asked for', async ({ page, context }) => {
  await page.goto('/settings/tokens');
  await expect(page).toHaveURL('/sign-in?next=/settings/tokens');
  await signIn(page, OWNER.username, 'not the password');
  await expect(page.getByRole('alert')).toHaveText('Wrong username or password.');
  await signIn(page, OWNER.username, OWNER.password);
  await expect(page.getByRole('heading', { name: 'API tokens' })).toBeVisible();

  // The session is out of reach of the scripts of the page.
  const [cookie] = await context.cookies();
  expect(cookie).toMatchObject({ name: 'slicebook_session', httpOnly: true, sameSite: 'Lax' });
  expect(await page.evaluate(() => document.cookie)).toBe('');
});

test('closing Slicebook signs out, unless one stays signed in', async ({ browser }) => {
  /** Close every page of a browser, and come back a minute later. */
  const comeBack = async (stay: boolean) => {
    const context = await browser.newContext();
    const page = await context.newPage();
    await page.goto('/sign-in');
    if (stay) await page.getByRole('switch', { name: 'Stay signed in' }).click();
    await signIn(page, OWNER.username, OWNER.password);
    await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible();
    // Loaded again, or in another tab: still the same person.
    await page.reload();
    await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible();
    const other = await context.newPage();
    await page.close();
    await other.goto('/projects');
    await expect(other.getByRole('heading', { name: 'Projects' })).toBeVisible();
    await other.goto('/api/v1/health');
    await other.evaluate(() => {
      const open = JSON.parse(localStorage.getItem('slicebook.open') ?? '{}') as { left?: number };
      if (open.left) localStorage.setItem('slicebook.open', JSON.stringify({ ...open, left: open.left - 60_000 }));
    });
    await other.goto('/projects');
    return { context, other };
  };
  const passing = await comeBack(false);
  await expect(passing.other).toHaveURL('/sign-in?next=/projects');
  // The server has forgotten it too: the cookie is worth nothing any more.
  expect(await passing.context.cookies()).toEqual([]);
  const staying = await comeBack(true);
  await expect(staying.other.getByRole('heading', { name: 'Projects' })).toBeVisible();
  const [cookie] = await staying.context.cookies();
  expect(cookie?.expires).toBeGreaterThan(Date.now() / 1000 + 29 * 86_400);
  for (const { context } of [passing, staying]) await context.close();
});

test('an invited person gets an account with fewer rights', async ({ page, browser }) => {
  const username = await join(browser, page, PASSWORD);
  await page.goto('/settings/people');
  await expect(page).toHaveURL('/settings');
  await expect(page.getByRole('link', { name: 'API tokens' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'People' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await signIn(page, username, PASSWORD);
  await expect(page.getByRole('main').getByText(username)).toBeVisible();

  // The browsers that are signed in, and this one among them.
  await page.getByRole('button', { name: 'Show: Signed-in browsers' }).click();
  await expect(page.getByRole('dialog').getByRole('listitem')).toHaveCount(1);
  await expect(page.getByRole('dialog').getByRole('listitem')).toContainText('This browser');
  await page.keyboard.press('Escape');

  // A form opens in a window, and its result shows on the line of the setting.
  await page.getByRole('button', { name: 'Change: Username' }).click();
  await page.getByRole('textbox', { name: 'Username' }).fill(`${username}-2`);
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('main').getByText(`${username}-2`)).toBeVisible();
});

test('two-step sign-in asks for a code, or a recovery code', async ({ page, browser, checkAccessibility }) => {
  const username = await join(browser, page, PASSWORD);
  await page.getByRole('link', { name: 'Turn on two-step sign-in' }).click();
  await page.getByRole('button', { name: 'Turn on: Two-step sign-in' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('img', { name: /^QR code/ })).toBeVisible();
  const secret = await dialog.getByLabel('Or type this key in the application').inputValue();
  await dialog.getByLabel('Code shown by the application').fill(totp(secret));
  await dialog.getByLabel('Your current password').fill(PASSWORD);
  await dialog.getByRole('button', { name: 'Turn on two-step sign-in' }).click();
  const codes = (await dialog.getByLabel('Recovery codes').inputValue()).split('\n');
  expect(codes).toHaveLength(10);
  await dialog.getByRole('button', { name: 'I saved them' }).click();

  const signOut = page.getByRole('button', { name: 'Sign out', exact: true });
  const code = page.getByLabel('Two-step code');
  // The first code was used to turn it on: only the next one can still be accepted.
  for (const answer of [totp(secret, 1), codes[0] ?? '']) {
    await signOut.click();
    await signIn(page, username, PASSWORD);
    await expect(code).toBeFocused();
    await code.fill(answer);
    await page.getByRole('button', { name: 'Sign in' }).click();
    await expect(page.getByText('recovery codes left')).toBeVisible();
  }
  await expect(page.getByText('On, 9 recovery codes left')).toBeVisible();

  // The phone and the codes are lost: the page gives a command, for whoever runs the server.
  await signOut.click();
  await signIn(page, username, PASSWORD);
  await page.getByText('Lost phone?').click();
  await checkAccessibility();
  const command = await page.getByLabel('On the server').inputValue();
  const [program = '', ...options] = command.replace('slicebook', process.env.CONTAINER ?? 'slicebook-e2e').split(' ');
  expect(execFileSync(program, [...options, username], { encoding: 'utf8' })).toContain(`Two-step sign-in is off for ${username}`);
  await page.getByRole('button', { name: 'Back' }).click();
  await signIn(page, username, PASSWORD);
  await expect(page.getByText('recovery codes left')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Turn on: Two-step sign-in' })).toBeVisible();
});

test('a forgotten password is replaced with a link', async ({ page, browser }) => {
  const username = await join(browser, page, PASSWORD);
  const owner = await browser.newContext({ storageState: OWNER_STATE });
  const people = await owner.newPage();
  await people.goto('/settings/people');
  await people.getByRole('button', { name: `Manage ${username}` }).click();
  await people.getByRole('button', { name: 'Link for a new password' }).click();
  const link = await readLink(people, /^Link to choose a new password/);
  await owner.close();

  await page.goto(link);
  await expect(page.getByText(`For the account ${username}.`)).toBeVisible();
  await page.getByLabel('New password').fill('another password for the tests');
  await page.getByRole('button', { name: 'Save password' }).click();
  await expect(page.getByText('Your new password is saved')).toBeVisible();
  await signIn(page, username, 'another password for the tests');
  await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible();

  // A link works once.
  await page.goto(link);
  await expect(page.getByRole('heading', { name: 'This link does not work' })).toBeVisible();
});

test('a token opens the API, within its rights', async ({ page, browser, playwright, baseURL }) => {
  await join(browser, page, PASSWORD);
  await page.goto('/settings/tokens');
  await page.getByRole('button', { name: 'New token' }).click();
  await page.getByLabel('Name').fill('script');
  await page.getByRole('button', { name: 'Create token' }).click();
  const secret = await page.getByLabel('Your token, shown only now').inputValue();
  await page.getByRole('button', { name: 'I copied it' }).click();
  const script = await playwright.request.newContext({
    baseURL,
    extraHTTPHeaders: { Authorization: `Bearer ${secret}` },
  });
  expect((await script.get('/api/v1/me')).status()).toBe(200);
  expect((await script.patch('/api/v1/me', { data: { username: 'other' } })).status()).toBe(403);
  expect((await script.get('/api/v1/users')).status()).toBe(403);
  await page.getByRole('button', { name: 'Revoke script' }).click();
  await page.getByRole('dialog', { name: 'Revoke script?' }).getByRole('button', { name: 'Revoke' }).click();
  await expect(page.getByText('No token yet.')).toBeVisible();
  expect((await script.get('/api/v1/me')).status()).toBe(401);
  await script.dispose();
});
