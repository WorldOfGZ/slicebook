# 0004 - File library readable without the application

Accepted, 2026-12-21

## Context

People keep 3D files for years. They must not depend on an application to find them again.

## Decision

Files are stored in named folders that make sense in a file explorer:

```
library/
  <project>/
    bracket.step/
      v001_bracket.step
    bracket.stl/
      v001_bracket.stl
      v002_bracket.stl
    _notes/assembly.md
    _attachments/
    _slicebook.json
```

- A file's folder keeps the extension, so `bracket.step` and `bracket.stl` have their own
  version numbers.
- Notes are also written as Markdown, and `_slicebook.json` holds what file names cannot say:
  version comments, origins, plates, journal. The database can be rebuilt from the library.
- SHA-256 hashes detect corruption and duplicates. They never appear in names.

## Consequences

- The database is right and the copies follow it: a note edited in the library is overwritten by
  the next change. No name of a person is written there.
- What the application did not write stays: a file of someone else is neither overwritten nor
  deleted with its project.
- Names must be valid everywhere a share may be read: case, reserved names and length are checked.
- Renaming a project moves a folder. The database and the disk cannot change in one transaction,
  so the move is recorded first and finished or undone at the next startup if it was interrupted.
- The same file in two projects takes twice the space. It is reported, not merged.

## Alternatives

- **Storage by hash**, as Git does: no duplicates and trivial renames, but unreadable without
  the application.
