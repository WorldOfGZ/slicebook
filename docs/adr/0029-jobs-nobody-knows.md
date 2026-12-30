# 0029 - People say where a job comes from, when its name does not

Accepted, 2026-12-23. Completes [ADR 0021](0021-printers-are-read.md), and replaces what it says of any other job.
Completed by [ADR 0052](0052-nothing-crosses-from-one-project-to-another.md).

## Context

A printer often works on something that Slicebook does not recognise. The project is not there yet, its file was renamed, or two
projects have a file of the same name. The home page then said that the printer does something else, and nothing could be done
about it: no offer at the end, and everything to type by hand for who wanted to write the print down.

Being wrong is worse than saying nothing, so the rules that recognise a file stay as they are. Yet the person next to the printer
knows the answer.

## Decision

- **Someone may say which project a job comes from**, while it prints, next to the line that says that the printer is busy. The
  job is then followed like any other, and proposed at the end. When the name fits several projects, these come first in the
  list. Nothing is asked by itself: a calibration cube is no question.
- **A print can be filled in from the printer**, even days later. The window that writes a print down reads the last jobs that
  the printer remembers, for whoever opens the list, and takes the date, the time and the filament of the one that is chosen.
  Those that were written down already are left out.
- **A job is looked at again while it prints.** A file that joins a project in the meantime is recognised within half a minute.
- **Names are for administrators.** They see the name of a job that nobody knows, on the home page and in the list. Everyone else
  sees the date, the time and the weight, which are enough to find a print of one's own. The API does not send the name to them.
- **Nothing more is kept.** What someone said stays with the printer until the job ends, then becomes an offer like the others.
  What the printer remembers is read, shown and forgotten. No name is saved or logged.

## Consequences

- Members learn that a printer worked, when and for how long, without learning on what.
- The list is only as long as the memory of the printer, and Moonraker lets people erase it. When the printer is off, the window
  says so, and the print can still be typed.
- A wrong choice does not have to be undone: whoever chose declines the offer, then fills the print in from the printer, in the
  right project.
- `PrinterSource.finished` also answers without a starting point, with the last jobs that it knows.

## Alternatives

- **Recognising more, with looser names**: some prints would land in the wrong project, and nobody would notice.
- **Proposing every job that ends**: most of the unknown ones are tests, and each would ask for an answer.
- **Keeping the unknown jobs in the database**: the printer has them already, and a journal that nobody asked for is what
  [ADR 0012](0012-optional-print-journal.md) refuses.
- **Showing names to everyone**: it tells the whole house what the others print.
