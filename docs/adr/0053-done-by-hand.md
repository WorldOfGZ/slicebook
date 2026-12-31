# 0053 - What is done by hand on an object is told, and never shown as printed when it is not

Accepted, 2026-12-31. Completes [ADR 0030](0030-settings-of-prints.md). Completed by [ADR 0054](0054-files-of-cura.md)
and [ADR 0056](0056-binary-movements.md).

## Context

The settings of a print do not say everything that decides whether it works. Someone paints supports under one wing, keeps them away from
a thread, paints the seam in a corner, makes the layers thinner near the top, and asks for a pause to put a magnet in. None of it is a
setting. It is written in the shape of the objects or in files next to it, and Slicebook said nothing of it: two versions that only
differ by their painted supports were "the same".

The settings can also mislead. Supports that are painted while supports are turned off are not printed, and supports that are turned on do
not mean that there are any on the plate.

## Decision

- **What was done by hand is named by object**: supports that are asked for or refused, whether painted or placed as a volume, the seam, the
  fuzzy skin, layers of another height, and a part of the height that has its own settings.
- **Between two versions, a fingerprint says that it was done in another way.** It is made from the painted triangles, and from
  where a volume stands. Neither the drawing nor its size is kept.
- **Supports that a slicer ignores are said to be ignored.** The rule was tried with OrcaSlicer 2.5.4, Bambu Studio 2.9.2 and PrusaSlicer
  2.7.2, on the same object: painted, placed, automatic or not, turned on or off.
- **Once a file is sliced, its G-code has the last word** on whether supports are printed. Slicers name what they lay down.
- **Pauses, changes of colour or of filament and added G-code are given with their height.** The message of a pause is kept, since someone wrote it
  for the person in front of the printer. An added G-code is only counted at its height: what it does is for the printer.
- **What a file cannot tell is not shown as absent.** A G-code does not say what was painted. Between a G-code and a project, Slicebook does not
  compare it.
- A few settings more get a common word: the order of the objects, the scarf joint, the wall generator, the gap to the supports and its
  layers, and the sizes that are corrected.

## Consequences

- Files that were there are read again after the update, one at a time, in the background.
- A large project takes a little longer to read: 1.1 seconds in place of 0.9 for one of 49 MB.
- A volume that asks for supports counts from the moment that it is there. Nobody checks that it touches the object.
- The movements of a `.bgcode` are packed. Its stops and its printed supports are not read.

## Alternatives

- **Showing the painted places on the object**: the slicer does it, with the tools to change them. It would mean sending the paint of each
  triangle to the browser.
- **Saying how much is painted**: a share of the surface means little, and two different paintings can have the same.
- **Reading only the settings, and trusting them**: that is what said "Supports: Yes" for a plate without any.
