# 0050 - What comes from outside has a size, a duration and a range

Accepted, 2026-12-30. Completes [ADR 0021](0021-printers-are-read.md), [ADR 0042](0042-a-bambu-lab-printer.md) and
[ADR 0044](0044-files-from-a-slicer.md).

## Context

A security audit read all of Slicebook in December 2026. Much of what it found had one cause: something that came from elsewhere was
trusted to be reasonable. A name of 200000 letters kept the server busy for minutes. A weight of 1e308 grams made the statistics of
everyone fail. A printer that sent one byte every few seconds held the lock of all the others. A plate of ten million squares froze the
browser of whoever opened the project.

None of it needs a bad intention. A program with a mistake, a disk that fails or another device at the same address does the same.

## Decision

- **Every number has a range, and every text a length**, where it comes in: a request, a printer, Spoolman, a file, a folder to
  import. What is out of range is refused there, and is never written down. Infinity and "not a number" are out of range.
- **An answer of a printer or of another server is refused whole** when one value makes no sense. Half of it would be a guess. The page shows
  the device as away, with the reason, and the others go on.
- **An exchange has an end.** The timeout of a socket starts again with each byte, so the whole exchange has a limit of its own
  (`integrations/patience.py`), and so do the size, the number of lines and the number of things in an answer.
- **A file is read by a process of its own**, as before, and what that process says or writes is limited too.
- **One file is still read in the server itself**: `metadata/sent.py` looks at the first bytes of what a Bambu Lab printer is working on. It
  runs again as the start of the file arrives, and starting Python each time would cost far more than the reading. It never unpacks more
  than a fixed size, all files together, looks at 500 of them at most, and goes through the bytes once.
- **A regular expression never goes back over what it has read.** Those that read long texts are written with possessive groups, or
  replaced with a loop.
- **Room on the disk is looked at before each piece**, and not promised in advance. A promise would let anyone announce the whole disk
  without sending a byte.
- **The browser defends itself too.** A file of a project may come from a stranger, so the viewer counts triangles before it makes room for
  them. An object that took the page away is not drawn by itself at the next visit.

## Consequences

- Limits that nobody should ever meet are in [the page of limits](../reference.md#limits). Someone who meets one is told which.
- A printer or a Spoolman that gives one absurd value is shown as away, where it was half shown before.
- An imported folder whose history is out of range loses that history, and not its files.

## Alternatives

- **Correcting the values**: a weight brought back to the maximum is a wrong weight that looks right.
- **Only limiting what strangers send**: most of these values came from a member, a token or a device of the house.
- **A process for each answer of a printer**: one start of Python every five seconds for each printer, on a NAS, day and night.
