# 0015 - Deleted items wait in a trash

Accepted, 2026-12-21

## Context

A version is the memory of what was printed, and one click could lose it. At the same time, keeping
what someone wanted to delete goes against [Privacy by Design](0011-privacy-by-design.md).

## Decision

- Projects, files, versions, notes, photos and links go to a trash. It erases them after 30 days, a
  duration that administrators can change. Anyone who can bring an item back can also erase it at
  once.
- The rows leave their tables and become the content of an entry. The files move to
  `/library/.trash`, on the same disk.
- Whoever could delete an item sees it in the trash: editors for the content of a project, owners for
  the project itself, administrators for everything.
- An item whose name was taken in the meantime comes back under another one.

## Consequences

- No query has to leave deleted rows out, and names are free again at once.
- The move is written down before it starts, and finished at the next start if it was interrupted.
- What the application did not put in a folder stays there, as before.
- Deleting frees no room until the trash is emptied. It shows the size of each item.

## Alternatives

- **A deletion date on every table**: simple to write, but every query, constraint and count must
  remember it, and forgetting once shows deleted data.
