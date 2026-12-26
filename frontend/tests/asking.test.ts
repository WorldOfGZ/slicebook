import { describe, expect, it } from 'vitest';

const SOURCES = import.meta.glob<string>('../src/**/*.{ts,vue}', { query: '?raw', import: 'default', eager: true });

/** What deletes without a question, and why that is right. Anything else asks with UiConfirm. */
const WITHOUT_A_QUESTION: Record<string, string> = {
  'api/upload.ts': 'It only cleans up after an upload that was already stopped, with a question.',
  'stores/session.ts': 'One signs out by oneself, and signs in again.',
  'views/PlannedPrints.vue': 'The file stays where it is, and one button puts it back on the list.',
  'views/settings/BackupPage.vue': 'A check that is stopped erases nothing, and starts again.',
  'views/settings/BrowsersDialog.vue': 'A browser that is signed out loses nothing.',
};

describe('what takes something away', () => {
  it('asks first', () => {
    const silent = Object.entries(SOURCES)
      .filter(([, source]) => source.includes('api.DELETE(') && !source.includes('<UiConfirm'))
      .map(([path]) => path.replace('../src/', ''));
    expect(silent.sort()).toEqual(Object.keys(WITHOUT_A_QUESTION).sort());
  });
});
