# Dependencies

## Python

`backend/requirements.txt` and `requirements-dev.txt` are written by hand: what we chose, with exact versions.
`requirements.lock` and `requirements-dev.lock` are made from them, and are what the image and CI install:
every package, indirect ones included, with its version and the fingerprints of its content. pip refuses
anything else.

```bash
python scripts/lock_dependencies.py             # after a change of the requirements
python scripts/lock_dependencies.py --upgrade   # also take the last indirect versions
pip install --require-hashes -r backend/requirements-dev.lock
```

The script prints what moved, indirect packages included: read their changelogs, then run every check of
[CLAUDE.md](../../CLAUDE.md#commands). A test fails while the two kinds of files disagree, which is what a pull
request of Dependabot does: it only knows the first kind.

## JavaScript

`package-lock.json` does the same for npm. Packages may not run a program while they are installed
(`.npmrc`).

## Images

A tag such as `python:3.15-slim` can be moved to something else by whoever publishes it, so `Dockerfile` also gives the
fingerprint of each image that it starts from. Dependabot proposes the new ones, except for two lines, to look at by hand
with the others:

| Line | Latest |
| --- | --- |
| `# syntax=` in `Dockerfile` | `docker buildx imagetools inspect docker/dockerfile:1.7` |
| `BUILDKIT` in `release.yml` | The last [release of BuildKit](https://github.com/moby/buildkit/releases), then `docker buildx imagetools inspect moby/buildkit:<version>` |

Without a move, the image does not get the fixes of Debian and Python any more. `security.yml` builds it every Monday and fails when
one that matters is waiting.

# Held back

Every dependency follows its latest release, except those below.

## Pillow: a flaw left out of the audit

- **What**: `security.yml` ignores CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9), published on 2026-12-22. It is in
  every version up to 13.0.0, the latest one.
- **Why**: a crafted image stops a program that divides pixels with `ImageMath`. Slicebook never does, nor do the
  parts of Pillow that it calls, and ruff refuses an import of `ImageMath`.
- **Lift when** a Pillow above 13.0.0 is out. A test fails as soon as the version changes: remove
  `--ignore-vuln` from `security.yml`, the rule in `ruff.toml`, the line of the test and this section.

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
