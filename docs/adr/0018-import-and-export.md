# 0018 - Folders come in and go out as folders

Accepted, 2026-12-22

## Context

People arrive with years of folders, named `arm_v2_final.stl`. Sending them through a browser one by
one is not realistic, and a browser cannot read a folder on every phone. They must also be able to
leave with everything.

## Decision

- **Import**: folders are copied by hand into `/library/_import`. An administrator sees what each one
  would become, and starts it. `arm_v1` and `arm_v2` become two versions of one file, texts become
  notes, pictures become photos and lose their position like any other.
- Files are copied, and the originals only go away when that was asked. What does not match its
  extension is left aside, and named.
- **Export**: a project becomes a zip of its folder in the library, with its history in
  `_slicebook.json`. It is written while it is sent: it needs no room.
- An exported folder that is imported comes back with its versions, comments, notes and prints.

## Consequences

- Importing needs access to the disk of the server, which only its administrator has.
- An import that a restart interrupts leaves a project with what was copied so far. The originals
  are still there.
- The names of accounts are neither in an export nor in what comes back.

## Alternatives

- **Sending a zip**: twice the size on the disk, and one more archive to distrust.
- **Watching the whole library for new files**: nobody would know which name means a new version.
