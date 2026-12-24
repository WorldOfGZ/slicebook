# 0041 - One plate sliced for two printers counts once

Accepted, 2026-12-24. Completes [ADR 0035](0035-a-complete-object.md) and [ADR 0038](0038-what-failed-on-a-plate.md).

## Context

Whoever has two printers slices the same plate for each of them, and keeps both files in the project. Each one counted as a part: the object
cost twice its price, and it was never complete after a single print. Someone had to say that one of the files is not a part of it, and
nothing on the page told them.

ADR 0038 already leaves out a file that only prints again some objects of a larger plate. The same objects, all of them, were left to people.

## Decision

- **Two files with exactly the same objects, for two printers, count once.** The names of the objects and of the printer both come from
  the file. As many of each name, and names that say something: `body` or `part` do not.
- **The one that was there first counts**, and the other one is put to zero, whichever is read first. A number that someone chose stays, and the
  other file gives way.
- **It is decided once**, when the objects of a file are read for the first time, like the rule of ADR 0038. Anyone can change it.
- **Prints of both files make objects**, each one with the cost of its own printer. That was already so.

## Consequences

- The cost of a complete object is the one of the first printer. The other one shows in the details of its file.
- Files that are there already do not change: a total would move without anybody having touched the project.
- When the file that counts is deleted, the other one stays at zero until someone counts it. Its line is still in the parts list.
- A G-code that does not name its objects, or its printer, says nothing: both files count, as before.

## Alternatives

- **The same objects for the same printer too**: a second file is as often a part that is needed twice, or another setting to compare.
- **Compare the shapes, or the weights**: supports and infill change with the printer, and a wrong guess would look as sure as a name.
- **Ask when the second file comes**: one more question at each upload, for an answer that the names give.
