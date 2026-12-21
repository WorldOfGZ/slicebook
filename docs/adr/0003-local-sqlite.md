# 0003 - SQLite on a local disk

Accepted, 2026-12-21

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
- PostgreSQL remains possible behind SQLAlchemy if a real need appears.

## Alternatives

- **PostgreSQL**: a second container and its upkeep, for no gain at this size.
