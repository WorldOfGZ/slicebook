import AxeBuilder from '@axe-core/playwright';
import { expect, test as base } from '@playwright/test';

/**
 * Every test fails if its page reports an error (a content security policy violation shows up
 * there) or contacts another site.
 */
export const test = base.extend<{ watch: void; checkAccessibility: () => Promise<void> }>({
  watch: [
    async ({ page, baseURL }, use) => {
      const problems: string[] = [];
      page.on('pageerror', (error) => problems.push(`error: ${error.message}`));
      page.on('console', (message) => {
        // The browser itself reports the expected 404 of an unknown share link.
        const expected = message.text().includes('status of 404');
        if (message.type() === 'error' && !expected) problems.push(`console: ${message.text()}`);
      });
      page.on('request', (request) => {
        const url = request.url();
        const local = url.startsWith(baseURL ?? '') || /^(data|blob):/.test(url);
        if (!local) problems.push(`third party: ${url}`);
      });
      await use();
      expect(problems).toEqual([]);
    },
    { auto: true },
  ],
  checkAccessibility: async ({ page }, use) => {
    await use(async () => {
      const { violations } = await new AxeBuilder({ page }).analyze();
      const summary = violations.map(({ id, nodes }) => `${id}: ${nodes[0]?.html}`);
      expect(summary).toEqual([]);
    });
  },
});

export { expect };
