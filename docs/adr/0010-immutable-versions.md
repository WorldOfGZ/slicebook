# 0010 - File versions are immutable and numbered

Accepted, 2026-12-21. Completed by [ADR 0032](0032-the-good-version.md) and [ADR 0037](0037-copies-and-checks.md).

## Context

Months later, the question is always the same: which file did I print, and what changed since?

## Decision

A version is never modified. A new upload of the same file adds a version with the next number,
its date, its hash and an optional comment. Restoring an old version adds a new one with its
content. A version may point to the versions it comes from: a sliced plate usually gathers
several meshes.

## Consequences

- The comment can be corrected: it is about the version, not part of it. The number of a deleted
  version is never given again.
- A reference to a version (a print, a share link, an origin) stays true forever.
- Space grows with each version. Deleting one is possible, explicit, and recorded.
- Cleaning personal data from a file never touches the version: it produces a copy (ADR 0011).

## Alternatives

- **Overwrite and keep a history aside**: the current file is easy to find, but every reference
  becomes ambiguous.
