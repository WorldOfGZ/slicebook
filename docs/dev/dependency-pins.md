# Dependencies held back

Every dependency follows its latest release, except those below.

## typescript (`frontend`, `e2e`)

- **Held at** `~6.0.3`. Latest: 7.1.2 on 2026-12-21.
- **Why**: `typescript-eslint` 8.76.0 accepts TypeScript below 6.1 only.
- **Lift when** `npm view typescript-eslint peerDependencies` accepts 7.x. Also remove the rule in
  `.github/dependabot.yml`.

## Overrides in `frontend/package.json`

- `minimatch`, `glob` and `parse5`: security floors. `js-beautify` (through `@vue/test-utils`) and
  `@intlify/eslint-plugin-vue-i18n` still accept releases with known advisories. Remove them when
  `npm audit` stays clean without them.
- `openapi-typescript` > `typescript`: it declares TypeScript 5 but works with 6. Remove it when
  its peer range includes 6.
