# 0021 - Printers are read by the server, and never commanded

Accepted, 2026-12-22. What it says of any other job is *Superseded* by [ADR 0029](0029-jobs-nobody-knows.md).
Completed by [ADR 0031](0031-spools-of-a-print.md), [ADR 0038](0038-what-failed-on-a-plate.md), [ADR 0042](0042-a-bambu-lab-printer.md)
and [ADR 0050](0050-what-comes-from-outside-is-bounded.md).

## Context

Knowing that a file of Slicebook is on the printer, and that it went well, is what makes a journal worth
filling in. Other tools already drive printers. The first one to support is Klipper through Moonraker,
which a Snapmaker U1 opens on the home network as it comes. Bambu Lab follows.

People slice, and send the G-code straight to the printer. Few of them put that G-code in Slicebook: they
keep the project of the slicer. Comparing contents, as planned at first, would then never find anything.

## Decision

- **Only reading.** The contract of a printer (`integrations/contract.py`) has no question that changes
  anything: no start, no stop, no upload. A mistake or an intruder cannot move a printer from here.
- **The server asks, never the browser.** A printer or a Spoolman at home works with an interface opened
  at a public address, and stays out of reach of the Internet.
- The server looks at a printer every 5 seconds while it works, every 20 when it waits, every minute when
  it is switched off. Plain requests are enough: no connection has to be kept open.
- **Recognising a file** is done in two steps. The same size, then the same content: it is that one. Or
  else the name, without what slicers add to it, when it is the one of a file or of an object on a plate,
  in a single project. This is only probable, and the interface says so. When two projects fit, or when
  the name is one that programs give ("Assembly"), nothing is said.
- **When a job of a project ends, the home page offers to write it down**, already filled in with what
  really happened. The offer goes when someone answers, or after 7 days. It is not a print: the journal
  still only holds what people write ([ADR 0012](0012-optional-print-journal.md)).
- **Any other job leaves no trace.** Its name is neither shown, logged nor kept. Only that the printer is
  busy, and how far it is.
- What a printer is doing stays in memory. The database keeps its address and the number of the last job
  that was looked at, so that an offer is never made twice, nor missed while Slicebook was off.

## Consequences

- An account sees which project is printed only if it can see that project. Accounts that only view see no
  printer.
- Slicebook installed away from home cannot reach a printer without a private network between them.
- A renamed G-code is only found by its content.
- Several printers can be added, each with its own name and address.

## Alternatives

- **The WebSocket of Moonraker**: news within a second, but a connection to keep, to open again and to
  test, for a progress that changes slowly.
- **Showing every job by its name**: handy, but it tells everyone what the others print.
- **Writing prints down by itself**: refused by ADR 0012.
