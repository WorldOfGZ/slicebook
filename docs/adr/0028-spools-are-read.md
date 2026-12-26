# 0028 - Spools are read, and never written

Accepted, 2026-12-23. Replaces a part of [ADR 0020](0020-integration-contract.md).
Completed by [ADR 0031](0031-spools-of-a-print.md), [ADR 0042](0042-a-bambu-lab-printer.md) and [ADR 0043](0043-what-a-filament-looks-like.md).

## Context

Until v0.2, writing a print down told Spoolman how much filament it had used, so that what was left on the spool followed.
That weight comes from the sliced file. It knows nothing of a purge by hand, of a filament that was cut, of a print that
nobody wrote down, nor of one that the printer stopped halfway. Each print moved the number of Spoolman a little further from
the spool on the shelf, with the look of a measure.

## Decision

- **Slicebook only reads the manager of spools.** `FilamentSource` has one question: which spools are there.
- **No integration can write elsewhere.** `Outgoing`, the only way out, has no method that changes something. Printers were
  already read and never commanded ([ADR 0021](0021-printers-are-read.md)): the rule is now the same for all.
- **A print still says which spools it used, and how much.** This is what was planned or typed, and it stays in Slicebook: it
  gives the cost of the print, and the prints that a spool was used for.

## Consequences

- What is left on a spool is only as right as Spoolman is. People correct it there, after they have weighed the spool for
  example.
- What was told before the update stays in Spoolman. What was still waiting to be told never will be.
- There is nothing to send again later, nor any doubt to show about what was counted. The code and the texts for it are gone.
- `told` leaves the spools of a print in the API.
- Spoolman gives the number of the last spool again, once it is deleted. A print then names its spools by their number and the
  date that they were added. Those written down before v0.3.0 get that date after the update, as soon as Spoolman answers,
  when it is not after them.

## Alternatives

- **A switch, off by default**: the same wrong numbers for those who turn it on, and all the code that sends once and only once.
- **Asking for the weight of the spool after each print**: right, but it is a gesture for Spoolman, which has a page for it.
