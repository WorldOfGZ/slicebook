import { execFileSync } from 'node:child_process';

import { expect, fitsEveryScreen, OWNER, OWNER_STATE, signIn, test } from './fixtures';

const CONTAINER = process.env.CONTAINER ?? 'slicebook-e2e';

/**
 * The first start, as its owner lives it. The other tests use the instance and the account made
 * here. On an instance that is already installed (a second run), it only signs in.
 */
test('install', async ({ page, checkAccessibility }) => {
  await page.goto('/');
  await page.waitForURL(/\/(setup|sign-in)$/);
  if (page.url().endsWith('/setup')) {
    await expect(page.getByRole('heading', { name: 'Welcome' })).toBeVisible();
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme });
      await checkAccessibility();
    }
    await fitsEveryScreen(page);
    await page.getByText('Where is the setup code?').click();
    const command = await page.getByLabel('Command that shows the code').inputValue();
    expect(command).toBe('docker exec slicebook python -m slicebook setup-code');

    const code = page.getByLabel('Setup code');
    await code.fill('AAAA-BBBB-CCCC');
    await page.getByLabel('Username').fill(OWNER.username);
    // The lists of common passwords load under the content security policy, and are used.
    const password = page.getByLabel('Password', { exact: true });
    await password.fill('Azerty123!');
    await expect(page.getByRole('status').filter({ hasText: 'Weak' })).toBeVisible();
    await password.fill(OWNER.password);
    await expect(page.getByRole('status').filter({ hasText: 'Strong' })).toBeVisible();
    await checkAccessibility();
    await page.getByRole('button', { name: 'Create my account' }).click();
    await expect(page.getByRole('alert')).toContainText('This is not the setup code');

    // The command above, on the container of the tests.
    const [program = '', ...options] = command.replace('slicebook', CONTAINER).split(' ');
    await code.fill(execFileSync(program, options, { encoding: 'utf8' }).trim());
    await page.getByRole('button', { name: 'Create my account' }).click();
  } else {
    await signIn(page, OWNER.username, OWNER.password);
  }
  await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible();

  // Trust the address that the server sees, so that each test can have its own (see fixtures).
  await page.goto('/settings/server');
  const change = page.getByRole('button', { name: 'Change: Trusted proxies' });
  await change.click();
  const hint = await page.getByText('The server sees you as').innerText();
  const address = /sees you as ([\da-f.:]+):/.exec(hint)?.[1] ?? '';
  if (!address.startsWith('10.')) {
    await page.getByLabel('Addresses').fill(address);
    await page.getByRole('button', { name: 'Save' }).click();
    await expect(page.getByRole('dialog')).toBeHidden();
    await expect(page.getByText(address)).toBeVisible();
    await change.click();
    await expect(page.getByText('The server sees you as 10.')).toBeVisible();
  }

  // Nobody shares before an administrator allows it. The address is where a greyed button leads.
  await page.goto('/settings/server?allow=sharing');
  const allow = page.getByRole('dialog', { name: 'Allow public sharing' });
  const allowed = page.getByText('Allowed: the owner of a project');
  await expect(allow.or(allowed)).toBeVisible();
  if (await allow.isVisible()) {
    await checkAccessibility();
    await page.getByLabel('Who to contact (optional)').fill('The workshop, workshop@example.com');
    await page.getByRole('button', { name: 'Allow sharing' }).click();
    await expect(allow).toBeHidden();
    await expect(allowed).toBeVisible();
  }
  await page.context().storageState({ path: OWNER_STATE });
});
