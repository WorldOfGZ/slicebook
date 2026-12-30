# Dependencies

| What | Who updates it | When |
| --- | --- | --- |
| Libraries of Python and JavaScript | [`dependencies.yml`](#the-weekly-update), with an assistant | The night from Friday to Saturday |
| Actions, and the images of `Dockerfile` | Dependabot | Monday |
| [Two lines](#images), and [what is held back](#held-back) when its condition is met | A maintainer | With the others |

Nothing is merged without a maintainer. GitHub also warns when a flaw is published, on any day.

## The weekly update

An assistant (Claude) reads what was published since our versions, looks in the code for what it touches, updates in
groups and runs our checks. The pull request says what moved, what it means for Slicebook, and what was left with the
reason. When nothing can move without a maintainer, it is an issue instead. While a pull request waits, no other is made.

- **A version waits 5 days** before it is taken, except for the fix of a flaw: a stolen package is often found by then. The
  pull request shows in bold the ones that are younger.
- **It only changes versions**, the files made from them, this page, and lines of code when a library changed its ways.
  Never a test, a workflow nor a setting: `scripts/dependency_update.py` refuses the whole of it otherwise.
- **The assistant cannot publish.** It installs what was just published, so its job is taken for one that somebody else may
  control: a token that only reads, and commands in a sandbox. Another job, without an assistant, checks its changes.

To start it by hand: **Actions > Dependencies > Run workflow**, on `main`. To do the same without it, follow the parts below.

It needs a GitHub App that may write contents, issues and pull requests, installed on the repository, because the checks
do not start on a pull request opened with the token of a workflow. The environment `bot`, limited to `main`, has its
variable `BOT_CLIENT_ID` and its secret `BOT_PRIVATE_KEY`. The secret `CLAUDE_CODE_OAUTH_TOKEN` of the repository, made with
`claude setup-token`, is the one of the first answer to issues.

## Python

`backend/requirements.txt` and `requirements-dev.txt` are written by hand: what we chose, with exact versions.
`requirements.lock` and `requirements-dev.lock` are made from them, and are what the image and CI install:
every package, indirect ones included, with its version and the fingerprints of its content. pip refuses
anything else.

```bash
python scripts/lock_dependencies.py             # after a change of the requirements
python scripts/lock_dependencies.py --upgrade   # also take the last indirect versions
python scripts/lock_dependencies.py --young x   # take x even when UV_EXCLUDE_NEWER leaves it out
pip install --require-hashes -r backend/requirements-dev.lock
```

The script prints what moved, indirect packages included: read their changelogs, then run every check of
[CLAUDE.md](../../CLAUDE.md#commands). A test fails while the two kinds of files disagree. Dependabot only knows the first
kind: when it proposes the fix of a flaw in Python, its pull request fails until the script is run.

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
- **Lift when** `npm view typescript-eslint peerDependencies` accepts 7.x.

## Overrides in `frontend/package.json`

- `minimatch`, `glob` and `parse5`: security floors. `js-beautify` (through `@vue/test-utils`) and
  `@intlify/eslint-plugin-vue-i18n` still accept releases with known advisories. Remove them when
  `npm audit` stays clean without them.
- `openapi-typescript` > `typescript`: it declares TypeScript 5 but works with 6. Remove it when
  its peer range includes 6.
