# 0025 - What a print costs is not what it sells for

Accepted, 2026-12-23. Completed by [ADR 0035](0035-a-complete-object.md) and [ADR 0038](0038-what-failed-on-a-plate.md).

## Context

The integration for costs gave one figure called "Cost". A margin was added to it, as one more part: people could read
neither what an object had cost them, nor what to sell it for. That margin was counted on the cost, 50 % on 10 giving 15,
while those who sell usually count it on the price, and nothing in the interface said which one it was.

## Decision

- **A cost and a sale are two answers.** `Cost.total` only holds what was spent: filament, electricity, wear, preparation,
  failed prints. `Cost.sale` holds the price, the price before tax, the margin and the tax. It is `None` for those who set
  neither a margin nor a tax, and the interface then speaks of no sale at all.
- **The margin is a part of the price before tax**: price = cost / (1 - margin). At 50 %, what costs 10 sells for 20. The
  tax is added afterwards.
- **An answer comes with the numbers it was made of** (`Cost.basis`): grams, price of a kilogram, power, share of failed
  prints. The interface shows them next to each amount. A print keeps them too, since prices change and the past does not.
- **Parts are rounded, then added up**, and not the other way round: what people read adds up to the total they read.
- **Failed prints count in an estimate, never in a print that was written down.** An estimate says what one good object
  costs, so the ones that work pay for the others: cost / (1 - share). A print that failed was written down with its own
  cost, which would then count twice.
- **The journal suggests, and sets nothing.** From 10 prints written down, the settings say which share of them failed, with a
  button to take it.
- **Lists only give the cost**, with that word in front of it. The price is in the details of a file.

## What was there before

Migration 0016 changes the margin that was set into the one that gives the same price: 50 % added to the cost becomes
33.3 % of the price. The margin leaves the cost of the prints written down, and becomes their sale. A project exported by
an older version is read the same way when it is imported. No selling price changes by itself.

## Consequences

- `cost.total` is lower than before in the API and in exports for those who had set a margin. The changelog says so.
- Another integration for costs answers with the same two parts, and gets its two groups of settings by naming them
  (`Group`). It may leave the sale out.
- The question holds the number of plates and whether the print was written down (`Work`). A field can be added to it
  without breaking an integration: the printer came with [ADR 0026](0026-prices-of-each-printer.md), and the
  material with [ADR 0027](0027-prices-by-material.md).
- `POST /integrations/{id}/example` works prices out before they are saved, for administrators, and keeps nothing.

## Alternatives

- **Keeping a margin on the cost, with a clearer name**: one figure less to convert, but not what the word means to those
  who sell.
- **Changing the way it is counted without converting**: every price would have risen by itself after an update.
- **An integration of its own for the sale**: two forms and two switches for one calculation.
