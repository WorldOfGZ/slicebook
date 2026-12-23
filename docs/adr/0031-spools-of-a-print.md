# 0031 - The printer says what it had loaded, before the file does

Accepted, 2026-12-23. Completes [ADR 0021](0021-printers-are-read.md) and [ADR 0028](0028-spools-are-read.md).

## Context

When a print is written down, Slicebook proposes the spool of each filament. It compared the colour of the file with those of the
spools. With the first prints of a real printer, this was wrong or found nothing:

- People leave the colours that their slicer starts with. A file said brown, and the printer worked with a caramel.
- The white and the red of a slicer look like no white and no red that is sold. Three spools were as close to that white.
- A computer finds a brown closer to a burgundy than a pure red to the red of a spool. An eye does not.
- Two spools of the same filament were a doubt, even when one of them had never been opened.

Meanwhile a Snapmaker U1 knows the brand, the material and the colour of what is in each head, from the chip of the spool or from
what someone typed on its screen. A manager of spools often knows when each one was last used.

## Decision

The clues are taken in this order, and the window says which one was followed:

1. **What was in the printer.** While a job prints, its brands, materials and colours are read with the rest of its state. They
   stay in memory until the job ends, because the printer forgets a spool as soon as it is taken out. They then join the offer.
2. **What was used around that print.** Of the spools that fit, the one that was last used between the start of the print and half
   an hour after its end. Only when a printer gave that end.
3. **The colour of the file**, compared as the eye does (CIE94 over CIELAB).

- **A doubt stays a doubt.** Spools that look nearly as close as the closest one are not told apart by their colour. Nothing is
  then chosen, and the likeliest ones come first in the list. The same goes when a spool of another colour was used at that time:
  the file must be wrong.
- Of several spools of the same filament, the only one that was ever used is taken: the others are still in their box.
- **The number of a chip is never asked.** It would tell one spool from its twins, and it follows an object that someone bought.
- **Nothing is written**, neither to the printer nor to the manager of spools.

## Consequences

- Offers hold the brand, the material and the colour of each filament. They go when someone answers, or after 7 days. Of a job
  that comes from no project, nothing is kept, as before.
- It starts with the prints that Slicebook sees at work. For older ones, or if it was off, the clues that are left are the last
  use and the file.
- `PrinterState.loaded` is optional. Other printers that run Klipper say nothing of it, and keep the two other clues.
- The price of a filament in a file follows the same comparison of colours ([ADR 0027](0027-prices-by-material.md)).
- The interface chooses, since it holds the filament and the spools. The comparison of colours is then written twice, with the
  same numbers in the tests of both.

## Alternatives

- **Reading the number of the chip**: the exact spool, but the manager of spools has to know that number too, and it is more than
  this needs.
- **Always taking the closest colour**: the white of a slicer is closest to a cream, whichever white was used.
- **Asking which spool is in which head, in Slicebook**: one more thing to keep right by hand, that the printer knows already.
- **Asking the server which spool it is**: one more request each time that a plate or a file is chosen.
