# 0038 - A plate says what failed on it, and the prints what an object came to

Accepted, 2026-12-24. Completes [ADR 0021](0021-printers-are-read.md), [ADR 0025](0025-cost-and-sale.md) and
[ADR 0035](0035-a-complete-object.md).
Completed by [ADR 0039](0039-several-objects-at-once.md), [ADR 0040](0040-a-complete-object-without-a-cost.md), [ADR 0041](0041-one-plate-for-two-printers.md)
and [ADR 0056](0056-binary-movements.md).

## Context

One object of a plate came loose. Its owner stopped it from the screen of the printer, and the three others came out well. Slicebook only
knew **Partial**: the whole plate counted as lost, and the object that was printed again looked like one more.

The other question was the opposite: after ten figures, a project said what it had cost in all, and nothing said what one came to.

## Decision

- **The objects of a plate are read from its G-code.** Slicers mark where each one starts and stops, for the printers that can leave one
  out: `EXCLUDE_OBJECT_*` for Klipper, comments in OrcaSlicer, PrusaSlicer and Bambu Studio. The filament between two marks is the weight
  of the object, and nothing else says it. Reading stops after 20 seconds: a part of the objects would be worse than none.
- **The printer says which ones it stopped.** Klipper keeps that list until its next job, and its history does not hold it. It is
  read while the print goes on, and proposed with it. A printer that went to the end without one of its objects gives a partial print.
- **People have the last word.** They tick what failed, on a plan of the plate and in a list. What the printer stopped is ticked already.
- **What is lost is a weight**: that of the objects that failed, less what the printer did not lay down. Time, wear and electricity follow
  the filament. Without the objects, people may type the weight. When nobody says anything, the whole print counts as lost: a cost
  that hides something is worse than one that is too high.
- **An object is complete when each of its parts came out well once**, from whichever print. Parts are known by their name, and
  [ADR 0035](0035-a-complete-object.md) says how many of each file an object takes.
- **What one came to is all that was spent for them**, what failed included, divided by how many are complete. Good parts that wait for
  others are left out: ten bodies and one pair of arms do not make one very expensive object. The hardware is not in it, because prints do not
  say whether it was bought.
- **A file that only prints again what another one holds counts for nothing in an object**, from the first time its objects are read. Only
  when every one of its names is on a larger plate, and when nobody chose a number. Anyone can change it.
- **Prints of the same file that went well are written down together**, at the request of someone, each one with its own time and
  weight. One where something was stopped always stays apart.

## Consequences

- G-code files that are there already are read again once, after the update.
- Two different parts with the same name are taken for one. Slicers name them after their file, so this is rare.
- A plate that holds four times the same figure makes one object of four figures, until someone says that a print makes several
  ([ADR 0039](0039-several-objects-at-once.md)).
- What the printer stopped while Slicebook was off is known for its last job only.

## Alternatives

- **Tell the objects apart by how they look in the G-code**: a wrong guess would look as sure as a mark.
- **Share the weight of a plate by the volume of its objects**: supports and infill are most of the difference between two objects.
- **Write successful prints down without asking**: the journal is a choice ([ADR 0012](0012-optional-print-journal.md)), and a printer does not see
  what came out badly.
- **Divide the cost by the number of prints**: a plate that was started again would make the object look cheaper.
