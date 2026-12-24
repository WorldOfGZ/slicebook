# 0036 - A note keeps what it said before

Accepted, 2026-12-24. Follows [ADR 0010](0010-immutable-versions.md) and [ADR 0011](0011-privacy-by-design.md).

## Context

Files never lose a version, and notes did. A paragraph deleted by mistake, or settings overwritten by those of a worse print, were
gone at the next save. Nobody copies a note before changing it.

## Decision

- **Saving a note keeps the text before it**, with its title and the date it was written on. Saving without a change keeps nothing.
- **All of them stay for as long as the note.** They are text: a hundred versions take less room than a photo.
- **They go with the note**: to the trash, back from it, and for good when the trash is emptied.
- **Someone can empty the history** of a note, after a question. What was written by mistake, a name or a password, has to be able to
  disappear at once, and not when the note does.
- **Going back is a change like another**: the text of the moment joins the history, so nothing is lost.
- **Only those who can change the note see them.** What was taken out of a note was often taken out for a reason, and whoever only
  reads sees the note as it is.
- **Nobody is named.** The history says when, and not who.
- **They are in the database only.** The Markdown file of the library, an export and a public link hold the note as it is.

## Consequences

- A project that is exported and imported starts again with its last notes.
- The history starts with this version: what notes said before the update is not known.

## Alternatives

- **Numbered files next to the note in the library**, as for the versions of a file: a note is changed ten times in an evening, and the
  folder would be made of drafts.
- **Keep the last ten, or those of the last month**: a limit to explain, for a few kilobytes.
- **Write down who changed what**: useful to a company, and one more piece of personal data for everyone else.
