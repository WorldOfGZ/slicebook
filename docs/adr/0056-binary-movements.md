# 0056 - The movements of a binary G-code are read, and packed again when they name someone

Accepted, 2026-12-31. Completes [ADR 0011](0011-privacy-by-design.md), [ADR 0038](0038-what-failed-on-a-plate.md) and [ADR 0053](0053-done-by-hand.md).

## Context

PrusaSlicer writes a `.bgcode` for the printers of Prusa: settings that are easy to read, then movements that are packed twice. MeatPack puts two characters in
a byte, and heatshrink points at what came just before instead of writing it again. Slicebook stopped at the first movement. Whoever has such a printer got
neither the pauses, nor the supports that are really printed, nor the weight of each object.

Two more things came out while looking:

- These printers know their objects by a number (`M486`), which Slicebook did not know, even in a text G-code.
- PrusaSlicer writes the notes of a print twice: among the settings, and as comments before the first movement. Public links gave the second ones to visitors, in
  a text and in a binary G-code. A start G-code can also show the name of a profile on the screen of the printer.

## Decision

- **Slicebook unpacks the movements itself**, in Python, and reads them as those of a text G-code. The result was compared with the converter of Prusa, line by
  line, for a file of PrusaSlicer 2.9.8. A block is unpacked as a whole wherever it can be, and not one character after the other.
- **All of it or nothing.** A block in an unknown form, larger than any slicer writes, or cut short, leaves the pauses, the supports and the objects unknown. The 20
  seconds of [ADR 0038](0038-what-failed-on-a-plate.md) hold for unpacking and reading together.
- **The objects of `M486` count like the others.** When a slicer also names them in its comments, the comments win.
- **A cleaned copy loses what is written twice.** The lines of the notes go wherever they stand, and the name of a personal profile goes from the messages for the
  screen, for the official name or for nothing.
- **A block that changes is packed again in the form of those around it.** The firmware of Prusa stops a print on a block that is not packed as the one before it.
  Both ways of packing have a place for what they leave as it is: the block is right, only longer.
- **The movements are only unpacked for a copy when they may say something**: the print has notes, or a profile that is not official. If nobody can read
  them then, the file is not given.

## Consequences

- G-code files that are there are read again once, after the update.
- Unpacking takes most of the time. A `.bgcode` of 47 MB, which makes 195 MB of text, takes 15 to 18 seconds with one recent processor, and a usual one of 5 MB less than
  two. With half of that processor, the large one gives up, and says what the settings say.
- In a cleaned copy, a block that changes takes twice the room of its text once packed. There is one as a rule, the first, and the file gains some 60 KB.
- A comment that a start G-code makes with the name of a profile stays. Nothing tells it from the words that someone chose for everyone to read.

## Alternatives

- **The library of Prusa (libbgcode)**: it is written in C++, and has to be built for each kind of processor, for a format that one short module reads.
- **Reading only the comments, which are easier to find**: the weight of an object is in the movements.
- **Writing the cleaned block in plain text**: the format allows it, other programs read it, and the printer stops in the middle.
- **A cleaned copy in plain text only**: the file would not be the one that was shared, and it would be four or five times as large.
