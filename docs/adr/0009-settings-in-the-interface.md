# 0009 - Settings live in the database, no `.env`

Accepted, 2026-12-21

## Context

Installing must not require editing configuration files, and changing a setting must not require
a restart.

## Decision

Every setting is edited in the interface and stored in the database. `compose.yaml` only holds
what the container needs before it starts: the port, the two volumes, the time zone, and the
owner of the files (`PUID`, `PGID`). Keys are generated in `/data` at the first start.

## Consequences

- Secrets of integrations are encrypted in the database and never returned by the API. The key is
  in `/data` too: this protects a leaked database, not a leaked volume.
- `SLICEBOOK_*` variables exist in the image for paths and tests. They are not settings.

## Alternatives

- **Environment variables**: familiar, but they need a file, a restart, and end up in backups
  and screenshots.
