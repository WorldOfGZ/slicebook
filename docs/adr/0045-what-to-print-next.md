# 0045 - What to print next is a list, and not a queue

Accepted, 2026-12-26

## Context

People know what they want to print long before a printer is free: a part that a friend asked for, the second half of an object. They
keep it in their head, or on paper next to the printer, and find out in the middle that a spool is nearly empty. Other
programs have a queue, which sends files to printers. Slicebook commands none ([ADR 0021](0021-printers-are-read.md)).

## Decision

- **A line is a version, its plate, and a number of times.** The same thing asked for again adds to its line. What is not sliced can
  be on the list: its time and its filament are then not counted, and the page says so.
- **One list for everyone.** Each person sees the lines of the projects that they can open, and changes those of the projects that they can
  change. A house has one set of printers.
- **It is part of the print journal** ([ADR 0012](0012-optional-print-journal.md)): a second view of the same page. Without a journal, nothing
  would ever take a line off, so there is no list either.
- **A good print that is written down counts once**, for the file that was printed, whatever its version, and for those that it was
  sliced from. Neither a print that failed nor a partial one does, nor one that ended before the line was there. Nothing puts a line back
  when a print is corrected: the number is one click away.
- **It says what the whole list takes, against what is left on each spool.** What the last good print really took comes before what the
  file says, as in the window that prints again. No filament is set aside, and Spoolman is told nothing
  ([ADR 0028](0028-spools-are-read.md)).
- **The order says when things were asked for**, and nothing more.
- A line goes with its version, also when that one is only in the trash. It is neither in the library nor in the export of a project: these
  keep what was made, and not what someone thinks of making.

## Consequences

- A print that nobody writes down stays on the list.
- Two people who print the same line at the same time are not told.
- A plate that holds several copies of an object counts once for this object, and the number is corrected by hand.

## Alternatives

- **A page of its own**: one more entry in a menu that has enough of them.
- **A list for each person**: two people of the same house would print the same part.
- **A status of the project, "to print"**: it says neither which file nor how many, and nothing takes it away.
- **Filament set aside for each line**: a number that is wrong as soon as someone prints something else.
