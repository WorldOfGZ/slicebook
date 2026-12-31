import { flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Backups, LibraryCheck } from '@/api/client';
import { useSession } from '@/stores/session';
import BackupPage from '@/views/settings/BackupPage.vue';

import { fail, open, serve } from './server';

const COPY = { name: 'slicebook-20261224-031200.tar.gz', made_at: '2026-12-24T03:12:00Z', size: 1_200_000 };
const backups = (more: Partial<Backups> = {}): Backups => ({ daily: true, copies: [COPY], problem: null, ...more });
const check = (more: Partial<LibraryCheck> = {}): LibraryCheck => ({ running: null, last: null, problem: null, ...more });
const RUNNING = { started_at: '2026-12-24T09:00:00Z', files: 1, total_files: 4, size: 25_000_000, total_size: 100_000_000 };
const LAST = { ended_at: '2026-12-24T09:05:00Z', files: 1204, damaged: [] };

async function start(routes: Record<string, unknown> = {}) {
  const losses = { pending: 0, files: [], more: 0 };
  const requests = serve({
    'GET /backups': backups(), 'GET /library/check': check(), 'GET /library/losses': losses, ...routes,
  });
  const wrapper = await open(BackupPage);
  await flushPromises();
  const click = async (text: string) => {
    const found = wrapper.findAll('button').find((one) => one.text() === text);
    if (!found) throw new Error(`no button "${text}"`);
    await found.trigger('click');
    await flushPromises();
  };
  return { wrapper, requests, click };
}

describe('the copy of the database', () => {
  it('says when the last one was made, and makes another', async () => {
    const { wrapper, click } = await start({ 'POST /backups': backups({ copies: [COPY, COPY] }) });
    expect(wrapper.text()).toContain('1.2 MB. Whoever has it can read everything');
    expect(wrapper.text()).toContain('One is kept in data/backups/daily.');
    await click('Copy now');
    expect(wrapper.text()).toContain('Copied.');
    expect(wrapper.text()).toContain('2 are kept in data/backups/daily.');
  });

  it('says why the last one failed, and that there is none', async () => {
    const { wrapper, click } = await start({
      'GET /backups': backups({ copies: [], problem: 'disk_full' }), 'POST /backups': fail(503, 'copy_failed'),
    });
    expect(wrapper.text()).toContain('The last copy could not be made.');
    expect(wrapper.text()).toContain('No copy yet.');
    expect(wrapper.text()).not.toContain('Download');
    await click('Copy now');
    expect(wrapper.get('[role="alert"]').text()).toContain('could not be copied');
    expect(wrapper.text()).not.toContain('Copied.');
  });

  it('is taken elsewhere, under its own name', async () => {
    const saved: Blob[] = [];
    URL.createObjectURL = vi.fn((blob: Blob) => {
      saved.push(blob);
      return 'blob:copy';
    });
    URL.revokeObjectURL = vi.fn();
    const names: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      names.push(this.download);
    });
    const older = { ...COPY, name: 'slicebook-20261223-031200.tar.gz' };
    const asks = fail(403, 'confirm_password');
    const answers = [asks, asks, new Response(new Uint8Array([31, 139, 8, 255]))];
    const { wrapper, click } = await start({
      'GET /backups': backups({ copies: [COPY, older] }),
      [`POST /backups/${COPY.name}/download`]: () => answers.shift(),
    });
    const answer = async (typed: boolean) => {
      await click('Download');
      expect(useSession().confirming).toBe(true);
      useSession().answer(typed);
      await flushPromises();
    };
    await answer(false);
    expect(wrapper.get('[role="alert"]').text()).toContain('your password is needed');
    expect(names).toEqual([]);
    await answer(true);
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
    expect(names).toEqual([COPY.name]);
    expect([...new Uint8Array((await saved[0]?.arrayBuffer()) ?? [])]).toEqual([31, 139, 8, 255]);
  });

  it('can be left to someone else, without touching the other settings', async () => {
    const known = [backups(), backups({ daily: false })];
    const { wrapper, requests } = await start({
      'GET /backups': () => known.shift(),
      'GET /settings': { settings: { trash_days: 7, daily_copy: true }, seen_address: null },
      'PUT /settings': (body: unknown) => body,
    });
    const daily = wrapper.get('[role="switch"]');
    expect(daily.attributes('aria-checked')).toBe('true');
    expect(wrapper.text()).not.toContain('They are deleted after 30 days.');
    await daily.trigger('click');
    await flushPromises();
    expect(requests.find(({ route }) => route === 'PUT /settings')?.body).toEqual({ trash_days: 7, daily_copy: false });
    expect(wrapper.get('[role="switch"]').attributes('aria-checked')).toBe('false');
    expect(wrapper.text()).toContain('kept in data/backups/daily. They are deleted after 30 days.');
  });

  it('says when the server does not answer', async () => {
    const { wrapper } = await start({ 'GET /backups': fail(500, 'internal') });
    expect(wrapper.find('section').exists()).toBe(false);
    expect(wrapper.text()).not.toBe('');
  });
});

describe('the check of the library', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('is followed until its end', async () => {
    const answers = [check(), check({ running: RUNNING }), check({ last: LAST })];
    const { wrapper, click } = await start({
      'GET /library/check': () => answers.shift(), 'POST /library/check': check({ running: { ...RUNNING, files: 0, size: 0 } }),
    });
    expect(wrapper.text()).toContain('Never checked.');
    await click('Check now');
    expect(wrapper.text()).toContain('0 of 4 files');
    await vi.advanceTimersByTimeAsync(1000);
    expect(wrapper.text()).toContain('1 of 4 files');
    expect(wrapper.text()).toContain('25 MB of 100 MB');
    expect(wrapper.get('[role="progressbar"]').attributes('aria-valuenow')).toBe('25');
    await vi.advanceTimersByTimeAsync(1000);
    expect(wrapper.text()).toContain('All 1,204 files are as they were.');
    expect(wrapper.find('[role="progressbar"]').exists()).toBe(false);
    // Nobody asks any more.
    await vi.advanceTimersByTimeAsync(5000);
    expect(answers).toEqual([]);
  });

  it('can be stopped, and is not followed once the page is left', async () => {
    const running = check({ running: { ...RUNNING, total_size: 0 } });
    const { wrapper, requests, click } = await start({
      'GET /library/check': running, 'POST /library/check': running, 'DELETE /library/check': check({ last: LAST }),
    });
    expect(wrapper.get('[role="progressbar"]').attributes('aria-valuenow')).toBe('0');
    await click('Stop');
    expect(wrapper.text()).toContain('All 1,204 files are as they were.');
    await click('Check now');
    const before = requests.length;
    wrapper.unmount();
    await vi.advanceTimersByTimeAsync(5000);
    expect(requests).toHaveLength(before);
  });

  it('lists what needs someone, with where it goes', async () => {
    const damage = { project_id: 'p1', project: 'Lamp', file_id: null, number: null };
    const { wrapper } = await start({
      'GET /library/check': check({
        problem: 'library_unavailable',
        last: {
          ...LAST,
          damaged: [
            { ...damage, trouble: 'missing', path: 'lamp/arm.stl/v001_arm.stl', file_id: 'arm', number: 1 },
            { ...damage, trouble: 'changed', path: 'lamp/base.stl/v001_base.stl', file_id: 'base', number: 1 },
            { ...damage, trouble: 'unreadable', path: 'lamp/_attachments/photo.jpg' },
          ],
        },
      }),
    });
    expect(wrapper.get('[role="alert"]').text()).toContain('The check did not go to its end.');
    expect(wrapper.text()).toContain('3 files need you.');
    expect(wrapper.findAll('li strong').map((one) => one.text())).toEqual([
      'lamp/arm.stl/v001_arm.stl', 'lamp/base.stl/v001_base.stl', 'lamp/_attachments/photo.jpg',
    ]);
    expect(wrapper.findAll('li a').map((one) => one.attributes('href'))).toEqual([
      '/projects/p1?file=arm', '/projects/p1?file=base', '/projects/p1',
    ]);
    expect(wrapper.text()).toContain('The disk cannot read it');
  });
});
