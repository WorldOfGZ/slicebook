# 0049 - A sheet holds what is ticked, and never who ticked it

Accepted, 2026-12-26. Builds on the parts list of [ADR 0035](0035-a-complete-object.md) and the supplies of [ADR 0048](0048-one-list-of-supplies.md).

## Context

The parts list says what one object takes. Whoever makes two of them counts by hand: how many plates are left, how many screws to buy, and what is in the
drawer already. The list of what to print next does not answer that: it holds plates from any project, and no screw.

## Decision

- **Each project has one sheet**: its parts list, for as many objects as one says, with a box for each print and for each item. It has a page of
  its own, with its own address.
- **What one has is a number, and not a mark.** Eight screws are enough for two objects and not for three. The box is empty again when someone goes from
  two to three, and ticked again on the way back.
- **A good print of the journal ticks a box by itself.** The number of ticked boxes is the larger of the two, those ticked by hand and those of the
  journal, and never their sum: a print that is ticked and then written down is one print. Someone can still untick it.
- **Untick everything starts again** and remembers when: prints from before then stay in the journal, and do not count any more.
- **What is not sliced yet is there too**, until something sliced stands for it: made from it, or with its name or the one of an object of its plates.
- **A filament that is too light is a line to buy**, worked out by the page from the spools of the moment. Only its tick is kept.
- **It is not a stock.** What is ticked for one project says nothing to another one.
- **Nobody is named.** The sheet does not say who ticked a box. It does not change the date of the project, is on no public page, and is neither in
  `_slicebook.json` nor in an export.
- **The paper is made by the browser**, as for [labels](0046-labels.md). Screws, inserts and magnets are drawn at their real size from their names, next
  to a ruler that tells whether the printer kept it. Its code holds `/b/` and the project in 22 characters, and opens the sheet once signed in.

## Consequences

- The rights are those of the project: whoever can only look reads the sheet and prints it, and ticks nothing.
- A new version of a file keeps what was ticked for it.
- Going back to an older version of Slicebook loses what was ticked, and nothing else.
- A drawing has no scale when the name of the item gives no size, or when it is longer than the paper. It says so.
- Someone who opens Slicebook at `localhost` gets a sheet without a code, since it would lead nowhere.

## Alternatives

- **Boxes on the parts list itself**: one place less, but its lines already hold a price, a button and a total, and a phone has no room for more.
- **One shopping list for all projects**: useful later. It needs these sheets first.
- **Counting down a stock**: each forgotten print or screw would make it wrong, and nobody would trust it.
- **A PDF made by the server**: set aside for labels already.
