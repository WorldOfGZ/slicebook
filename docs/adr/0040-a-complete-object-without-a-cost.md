# 0040 - A complete object needs neither a cost nor a sliced file for each part

Accepted, 2026-12-24. Completes [ADR 0038](0038-what-failed-on-a-plate.md).

## Context

A project had all its parts, and its page said that no object was complete. Two things were in the way, and the page named neither.

Only the prints with a cost were counted. Those that were written down before Cost was switched on had none, so their parts did not
exist. And the part that had failed on a plate was printed again from the project of the slicer, a `.3mf`: people open it, leave the
rest of the plate out, and send it to the printer. Only a sliced file said what it makes, so that print made nothing.

## Decision

- **Every print of the object counts, with or without a cost.** What one came to is still worked out from the prints that have one, and is
  only shown when they make a complete object together. Otherwise the page gives the number of objects and says that the cost is unknown.
- **A print of a file that is not sliced makes the parts that the file names**: the objects of the plate, or the mesh itself. They take the
  place of a part that failed. Such a file never adds a part to what an object takes.
- **When something failed before, that is what was printed again.** The project names the whole plate, and not what was left out before
  slicing. The weight decides: closer to the whole plate than to what failed, and all of it was made. Much lighter than the plate while nothing
  had failed, nobody knows what it was, and it counts for nothing.
- **The page names what is missing**, and leads to the parts list, where a file can be taken out of the object.
- **The costs of older prints are worked out on demand**, with the prices of today. Those that have one keep it.

## Consequences

- The weight that is compared is the one of the sliced plate. Supports or another infill change it, by less than the half that would be needed
  to be wrong.
- Two objects with the same name are still taken for one, as in ADR 0038.
- A print whose file is gone, or that has no file, makes no part. The list of what is missing shows it.

## Alternatives

- **Work the missing costs out by themselves**: prices of today on a print of last year is a choice, and nobody would know that it was made.
- **Ask which objects were printed, for every print of a project of a slicer**: one more question on each one, for an answer that the last failure
  already gives.
- **Leave out what one came to as soon as one print has no cost**: a single old print would hide it for good.
