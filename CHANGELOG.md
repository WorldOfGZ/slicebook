# Changelog

New entries go under `[Unreleased]`, one or two lines each. Versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Features

- Foundations: container image for amd64 and arm64, health check at `/api/v1/health`, interface in
  English and French with light and dark themes, public pages confined to `/s/`.
- Visual direction: grey stage, one yellow for actions, Archivo served by the application
  (`docs/DESIGN.md`).
- Accounts: installation with a setup code, sign-in with an optional two-step code, three roles,
  invitations and forgotten passwords through one-time links, export and deletion of one's data.
- Pages seen before signing in show a printed object next to the form, and fit phones, tablets and
  wide screens.
- Passwords need 8 characters, and an indicator says whether a new one is weak, medium or strong.
- Settings take one line each, and their forms open in a window.
- API tokens with rights and an end date, and an activity log that deletes itself.
- Projects: files with numbered versions, comments, restoration, notes in Markdown, photos, links and
  people with three roles. Everything is also readable in the `library` folder.
- Trash: what is deleted can come back for 30 days, an adjustable duration, or be erased at once.
- Large files are sent in pieces that adapt to the proxy, and go on after a lost connection.
- Photos lose their position and every other trace of the camera before they leave the browser.
- An API token can be limited to one project.
- Commands in the container: `setup-code` and `new-password`.

### Fixes

- Help texts open in a small panel, instead of running across the page.

### Breaking changes

- None.
