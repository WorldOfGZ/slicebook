# 0003 - SQLite on a local disk

Accepted, 2026-12-21. Completed by [ADR 0037](0037-copies-and-checks.md).

## Context

An instance serves one person, a household or a small team. Nobody wants to administer a
database server for that. Many users keep their files on a NAS.

## Decision

SQLite in WAL mode, through SQLAlchemy 2, with Alembic migrations applied at startup. The
database lives in `/data`, always a local disk. Files live in `/library`, which may be a network
share.

## Consequences

- WAL relies on shared memory and locks that NFS and SMB do not provide reliably: a database on
  a share can be corrupted. The documentation and `compose.yaml` say so.
- A backup is a snapshot made by SQLite (`VACUUM INTO`), never a copy of the file while the
  application runs: in WAL mode, recent writes are in another file.
- Before an update that changes the schema, a compressed snapshot goes to `/data/backups`: 3 at most, for
  30 days, 200 MB together, and none when the disk is almost full. An update never fills a disk, and
  never waits for a copy that cannot be made.
- PostgreSQL remains possible behind SQLAlchemy if a real need appears.
- To change a table, SQLite needs a new one, and dropping the old one deletes what refers to it when
  foreign keys are on. Migrations therefore run with foreign keys off, in a single transaction, and
  check them before the end. A test fills every table and goes through each migration, both ways.

## Alternatives

- **PostgreSQL**: a second container and its upkeep, for no gain at this size.
