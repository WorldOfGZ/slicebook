# 0009 - Settings live in the database, no `.env`

Accepted, 2026-12-21. Completed by [ADR 0037](0037-copies-and-checks.md).

## Context

Installing must not require editing configuration files, and changing a setting must not require
a restart.

## Decision

Every setting is edited in the interface and stored in the database. `compose.yaml` only holds
what the container needs before it starts: the port, the two volumes, and the owner of the files (`PUID`,
`PGID`). There is no time zone to give: the server counts in UTC, and each browser shows its own time. The key of the
instance is generated at the first start, in `/data/secret.key`.

## Consequences

- Two-step secrets, and later those of integrations, are encrypted in the database. Sessions, tokens
  and links are stored as fingerprints made with the same key. It is in `/data` too: this protects a
  leaked database, not a leaked volume.
- A backup needs both files. Without the key, everyone signs in again, tokens stop working and
  two-step sign-in has to be reset.
- `SLICEBOOK_*` variables exist in the image for paths and tests. They are not settings.

## Alternatives

- **Environment variables**: familiar, but they need a file, a restart, and end up in backups
  and screenshots.
