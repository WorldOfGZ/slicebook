# 0037 - The database is copied every day, and the library checked on demand

Accepted, 2026-12-24. Completes [ADR 0003](0003-local-sqlite.md), [ADR 0009](0009-settings-in-the-interface.md) and
[ADR 0010](0010-immutable-versions.md). Completed by [ADR 0051](0051-rights-are-checked-again.md),
[ADR 0052](0052-nothing-crosses-from-one-project-to-another.md), [ADR 0055](0055-files-that-say-less.md) and
[ADR 0057](0057-a-copy-in-the-browser.md).

## Context

Backing Slicebook up meant stopping it: a copy of the folder of a database in use may be damaged, and nobody knows before the day
it is needed. Most people did not stop it, or made no copy. The library has the opposite problem. Its files never change, so any tool
can copy them, but a disk that fails or a file deleted by hand says nothing, and the damage then goes into the copies too.

## Decision

- **One copy of the database a day, on by default**, while people work. SQLite writes it whole at one point (`VACUUM INTO`), so there is
  nothing to stop. A server that sleeps at night makes it when it wakes up.
- **The key goes with it**, in the same archive. Alone, the database gives back neither tokens, nor two-step sign-in, nor the passwords
  of integrations.
- **The last 7 are kept**, in `data/backups/daily`, readable by the application only. A copy never fills the disk: without enough room,
  none is made, and the settings say so.
- **Files are not in it.** They are most of the size, they never change, and tools that copy folders do it well. Nothing would be
  gained by a second copy on the same disk.
- **A copy on the same disk is not a backup.** The page and the documentation say it: it is what to take elsewhere. Slicebook sends it
  nowhere.
- **Once the daily copy is switched off, those that are there go after 30 days**, the ones made by hand included (since 0.4). No newer one
  takes their place any more, and they would keep accounts that were deleted since. 30 days is what the copies made by updates last.
- **What can be made again is not in it either**: pictures, previews, light copies. When a copy was put back without them, sliced files
  are read again, and the interface proposes to draw the objects.
- **An older copy puts the library back in order.** Each copy carries a mark. The first start on it looks for the files that are not
  where the database says, because a project was renamed or a file deleted since, and moves them back. A file is recognised by its
  size and its hash, never by its name alone. Nothing is overwritten, and what came since stays where it is.
- **The library is checked when someone asks.** Every version is read again and compared with the fingerprint that it got when it
  came. Photos have none: they only have to be there.
- **A check repairs nothing.** Unlike a copy that is put back, nobody asked for it. It says what is missing, what changed and what the disk cannot read, with the path, because people know where
  their other copy is. A library that is out of reach is not a library whose files are all missing: the check stops and says so.
- Two commands do the same for scripts: `backup` prints the path of the copy, `check-library` ends with an error when a file needs someone.

## Consequences

- What is deleted, an account for example, stays in the copies until 7 newer ones took their place. `PRIVACY.md` says it.
- Whoever reads a copy has the database and its key: [ADR 0009](0009-settings-in-the-interface.md) separated them against a database that
  leaks alone. The archive is as precious as the whole `data` folder, and it has to be encrypted when it leaves the house.
- A check reads the whole library: hours for a terabyte on a network share. It is followed on its page, can be stopped, and does not
  survive a restart.
- The result only holds identifiers. A file that was deleted since is not named any more.

## Alternatives

- **Send the copies to another machine**: a protocol, a password and a failure to handle for each kind of storage. Tools that do only that
  exist, and work better.
- **A download button**: the accounts and their keys would be one stolen session away. There is one since
  [ADR 0057](0057-a-copy-in-the-browser.md), once the password is typed again.
- **Check the library every month by itself**: a disk that spins for a night, without anybody knowing why.
- **Give the file back from another version of the same content**: rare, and a repair that nobody asked for hides a dying disk.
