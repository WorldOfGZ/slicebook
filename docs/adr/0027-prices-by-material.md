# 0027 - A filament costs what its spool does

Accepted, 2026-12-23

## Context

The estimate of a sliced file added all its filaments up into one weight, at the usual price: a kilogram of TPU cost as much
as a kilogram of PLA. The prices that people keep in their manager of spools only served once a print was written down.

## Decision

- **Each filament of a file is priced by itself**, with the first of these that is known:
  1. the spool of the same material whose colour is the nearest, with the tolerance that already proposes a spool for a
     print. Between two that are as near, the last used one;
  2. the middle price of the spools of that material: a colour that is not at hand is bought at about that price;
  3. the price typed for that material in the settings of costs;
  4. the usual price.
- **A spool always comes before a price that was typed.** So the settings only ask for the materials that no spool prices, and
  say what the spools give for the others. They list the materials of the sliced files: nobody has a list to write.
- **The cost says where each price comes from** (`Cost.filaments`), since four rules that cannot be seen would look like
  mistakes.
- **A zero is not a gift in a manager of spools.** It is what a price that nobody typed looks like. The price of the kind of
  filament counts instead, and people are warned where the cost is shown, in the settings, and on the card of the spool. A zero
  that is typed in Slicebook is a price.
- **A price goes with the weight that it was given for**: the one of a spool with the weight of that spool, the one of a kind of
  filament with the weight of that kind. 500 g for 15 is 30 a kilogram.
- **The spools are read at most once a minute for costs**, and kept in memory only. [ADR 0020](0020-integration-contract.md) had
  set aside reading them for each page, because it is slow, and empty when the manager sleeps. The last answer stays while the
  manager is away, and it is not asked again for 5 minutes.

## Consequences

- The estimate of a file changes when a price does, or when a spool is bought. A print keeps the cost of its day.
- `Work.filament` has one line for each filament, with its material. An integration for costs may answer without
  `Cost.filaments`: the interface then shows the weight and the average price, as it does for the prints of before.
- A kind of setting is added, `MaterialPrices`. Any integration for costs can use it, and Slicebook makes the fields.
- `GET /materials` lists the materials of the sliced files and what their spools cost, for administrators.
- Materials are compared by their name, without capitals nor extra spaces. "PLA+" is not "PLA": nothing is guessed.
- A price that comes from the spools can only be corrected where they are managed.

## Alternatives

- **A page for the materials**: room for temperatures and notes one day, but one more page for three numbers.
- **A price under each file**: right where it is seen, but it would have to be typed again for the next file.
- **Asking which spool each file is for**: exact, but it is what a print is for.
