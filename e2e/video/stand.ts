import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import type { Page } from '@playwright/test';

import { ROOT } from '../screenshots/instance';

/** For a page that draws the object of the films (object.js): it finds all it needs under /film/. */
export const IMPORTS =
  '<script type="importmap">{"imports": {"three": "/film/three/build/three.module.js", "three/addons/": "/film/three/examples/jsm/"}}</script>';

/** Answer to what such a page asks. The files come from here, and the page itself from `body`. */
export async function serve(page: Page, address: string, body?: () => Promise<string>): Promise<void> {
  await page.route(`${address}/film/**`, async (route) => {
    const path = new URL(route.request().url()).pathname.slice('/film/'.length);
    if (!path && body) return route.fulfill({ contentType: 'text/html', body: await body() });
    const from = path.startsWith('three/') ? join('frontend', 'node_modules', path) : path === 'object.js' ? join('e2e', 'video', path) : join('docs', 'examples', 'library', path);
    return route.fulfill({ contentType: path.endsWith('.js') ? 'text/javascript' : 'model/stl', body: readFileSync(join(ROOT, from)) });
  });
}
