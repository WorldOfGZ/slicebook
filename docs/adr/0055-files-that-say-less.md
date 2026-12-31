# 0055 - A file that says less after an update is reported

Accepted, 2026-12-31. Completes [ADR 0016](0016-browser-draws.md) and [ADR 0037](0037-copies-and-checks.md).

## Context

An update that finds more in files has them all read again. What the new version found took the place of what the older one knew, whatever it was.
Someone who found plates empty after an update could not tell what had happened, nor whether other files had lost something too. That time, the files
were well read and the page was wrong. Nothing would have said it if it had been the other way round.

The tests read real files of each slicer, and updates are tried from every published version. They only know the files that they were given. The
library of someone else has other slicers, other versions of them, and files that a program or a site changed.

## Decision

- **Two readings of a file are compared.** A version never changes once it came ([ADR 0010](0010-immutable-versions.md)): when it says less, something is
  wrong with what reads it, or with the disk.
- **Only what is not said any more counts.** Something new, or another value, is what an update is for. What was off, empty or at zero is not missed.
- **It is remembered with the version**, by the names of the details and nothing of their content. It stays there until a later reading finds it again: the next
  update compares with what this one found, and would take it for something that never was.
- **A file that could not be read at all keeps what it said**, as before, and is reported too. A file that is gone is not: the check of the library says it.
- **Administrators see the list next to the check of the library**, in the settings and nowhere else. It is about the installation, and concerns nobody
  who prints. They have the files read again, or empty the list.
- **The logs say it too**, with the kind of the file and the names of the details, so that a report needs nothing else to start from.
- **The same comparison judges each release.** The check that updates every published version sends it a file of each slicer, and fails when one of them says less.

## Consequences

- Nothing is put back by itself. A value that is gone may have been wrong, and showing an old one next to new ones would hide it.
- The files that wait for a project are not compared: they stay a few days, and nobody relies on what they say.
- A detail that a release stops telling on purpose is reported once. The release has to say it, or to clean the list in its migration.
- What was lost before this version is not known.
- A page that shows badly what was well read is not seen here. That is for the tests of the interface.

## Alternatives

- **Keep the older value when the new one is missing**: the regression would stay hidden for good, and so would an old mistake that was corrected.
- **A warning on the page of each file**: people would meet it who can do nothing about it.
- **Send the report by itself**: a call that nobody chose ([ADR 0011](0011-privacy-by-design.md)).
- **Keep a whole copy of the older details**: twice the size, for something that the list of names already tells.
