# 0032 - The good version is chosen, and never guessed

Accepted, 2026-12-23. Completes [ADR 0010](0010-immutable-versions.md).

## Context

The last version of a file stood for it everywhere: on its page, in the list of projects, in public links. But the last one is often
a try. After a slot that is too narrow and a wall that is too thin, people know that the second version is the one that holds, and
nothing said it. A link sent to a friend gave the try, and months later nobody remembered which one to print.

## Decision

- **A file has one good version, or none.** `File.good` holds its number. Null, the usual case, means the last one, whichever comes
  next.
- **One rule decides which version stands for a file**: the good one if it is still there, or else the last one. The page of the
  project, the list of files, the list of projects, the picture of a project and public links follow it.
- **It is a box to tick**, on the details of each version, as soon as a file has two. Adding a version changes nothing to it.
- **Slicebook proposes, and people choose.** When a print that came out well is written down, its window proposes the version that
  was printed, and the ones that it was sliced from. The box is empty: a print that holds together may still be the wrong object.
- A link to one version keeps giving that one. What was shared on purpose does not move.
- It is written in `_slicebook.json`, so an export brings it back.

## Consequences

- A public link to a project changes what it gives when the good version changes. This is what it is for.
- What was just sent is shown even when it is not the good version, so that nobody wonders where their file went.
- While the good version is in the trash, the last one stands in for it. Once restored, it is the good one again.
- **Print again** says when the file that it found is not the good version.

## Alternatives

- **The last version that printed well**: wrong as soon as someone prints a draft, and it moves without anybody asking.
- **A state on each version**, such as draft, good or bad: three words to keep right, for one question.
- **Restoring the good version so that it becomes the last**: what people did. It copies the file, and the next try hides it again.
